"""
Model backends for the pricing pipeline.

claude-code (default): runs `claude -p` on the owner's Claude Code subscription.
api: the Claude API, added in a later plan once the subscription is the bottleneck.
"""
import json
import re
import subprocess
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parents[2]
TIMEOUT_S = 600
# A short system prompt and only the Read tool keep each call ~12x cheaper than a default session
# (measured: $0.38 -> $0.03 equivalent for a trivial call), which stretches the subscription's limits.
SYSTEM_PROMPT = ("You transcribe health center sliding fee schedules into JSON exactly as instructed. "
                 "Use the Read tool to open the files you are given. Never guess a number.")
# Several phrasings seen across Claude Code versions ("usage limit reached", "5-hour limit reached ∙ resets 3pm",
# "You've hit your limit", "Weekly limit reached").
_LIMIT = re.compile(r"usage limit|rate limit|limit reached|hit your limit|limit will reset|\bresets\b", re.I)
# A dropped connection or DNS failure: worth a retry in minutes, not a wait for the usage limit to reset.
_NETWORK = re.compile(r"ENOTFOUND|ECONNRESET|ECONNREFUSED|ETIMEDOUT|EAI_AGAIN|can't reach|connection dropped", re.I)
EXIT_NETWORK = 4  # batch scripts exit with this when they stop on network errors (sweep.sh retries soon)


def is_network_error(text) -> bool:
    return bool(_NETWORK.search(str(text or "")))


class BackendError(Exception):
    """The model call failed; this organization can be retried later."""


class UsageLimitReached(BackendError):
    """The subscription's usage limit was hit; stop the batch and resume after the reset."""


class PassResult(TypedDict):
    output: dict
    cost_usd: float


class ClaudeCodeBackend:
    def __init__(self, model: str = "opus", runner=subprocess.run, tools=("Read",), system_prompt: str = SYSTEM_PROMPT,
                 allowed=None):
        self.model = model
        self.runner = runner
        self.tools = ",".join(tools)
        self.allowed = ",".join(allowed) if allowed else self.tools  # permission rules, e.g. Bash(pdftotext:*)
        self.system_prompt = system_prompt

    def run(self, prompt: str, schema: dict) -> PassResult:
        argv = ["claude", "-p", prompt, "--output-format", "json", "--json-schema", json.dumps(schema),
                "--allowedTools", self.allowed, "--tools", self.tools, "--strict-mcp-config", "--disable-slash-commands",
                "--system-prompt", self.system_prompt, "--no-session-persistence", "--model", self.model]
        try:
            proc = self.runner(argv, capture_output=True, text=True, timeout=TIMEOUT_S, cwd=ROOT)
        except subprocess.TimeoutExpired as e:
            raise BackendError(f"claude timed out after {TIMEOUT_S}s") from e
        except FileNotFoundError as e:
            raise BackendError("claude CLI not found on PATH; install Claude Code or run from a shell where `claude` works") from e
        try:
            res = json.loads(proc.stdout)
        except json.JSONDecodeError:
            res = None
        if not isinstance(res, dict):
            text = (proc.stdout or proc.stderr or "").strip()[:300]
            if _LIMIT.search(text):
                raise UsageLimitReached(text)
            raise BackendError(f"claude exited {proc.returncode} without JSON: {text}")
        if res.get("is_error") or proc.returncode != 0:
            text = str(res.get("result", ""))[:300]
            if _LIMIT.search(text):
                raise UsageLimitReached(text)
            raise BackendError(f"claude error (exit {proc.returncode}): {text}")
        output = res.get("structured_output")
        if output is None:
            try:
                output = json.loads(res.get("result", ""))
            except (TypeError, json.JSONDecodeError) as e:
                raise BackendError("claude returned no structured output") from e
        if not isinstance(output, dict):
            raise BackendError("claude output is not a JSON object")
        return {"output": output, "cost_usd": float(res.get("total_cost_usd") or 0)}


def get_backend(name: str, model: str) -> ClaudeCodeBackend:
    if name == "claude-code":
        return ClaudeCodeBackend(model=model)
    raise ValueError(f"backend {name!r} is not available yet; the API backend comes in a later plan")
