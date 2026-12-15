import json
import subprocess
import unittest

from tests.pricing import _paths  # noqa: F401
from backends import BackendError, ClaudeCodeBackend, UsageLimitReached, get_backend
from concerns import Concern


def fake(stdout="", code=0, calls=None):
    def run(argv, **kw):
        if calls is not None:
            calls.append(argv)
        return subprocess.CompletedProcess(argv, code, stdout=stdout, stderr="")
    return run


OK = json.dumps({"type": "result", "is_error": False, "structured_output": {"a": 1}, "total_cost_usd": 0.12})


class ClaudeCode(unittest.TestCase):
    def test_custom_tools_and_system_prompt_are_passed(self):
        calls = []
        ClaudeCodeBackend(runner=fake(OK, calls=calls), tools=("WebSearch", "WebFetch"), system_prompt="S").run("p", {})
        argv = calls[0]
        self.assertEqual(argv[argv.index("--tools") + 1], "WebSearch,WebFetch")
        self.assertEqual(argv[argv.index("--allowedTools") + 1], "WebSearch,WebFetch")
        self.assertEqual(argv[argv.index("--system-prompt") + 1], "S")

    def test_allowed_tools_can_be_narrower_than_tools(self):
        """The verifier gets Bash, but may only run pdftotext and pdftoppm with it."""
        calls = []
        ClaudeCodeBackend(runner=fake(OK, calls=calls), tools=("Read", "Bash"),
                          allowed=("Read", "Bash(pdftotext:*)", "Bash(pdftoppm:*)")).run("p", {})
        argv = calls[0]
        self.assertEqual(argv[argv.index("--tools") + 1], "Read,Bash")
        self.assertEqual(argv[argv.index("--allowedTools") + 1], "Read,Bash(pdftotext:*),Bash(pdftoppm:*)")

    def test_returns_structured_output_and_cost(self):
        r = ClaudeCodeBackend(runner=fake(OK)).run("p", {"type": "object"})
        self.assertEqual(r, {"output": {"a": 1}, "cost_usd": 0.12})

    def test_falls_back_to_result_text_json(self):
        out = json.dumps({"is_error": False, "result": '{"a": 2}', "total_cost_usd": 0})
        self.assertEqual(ClaudeCodeBackend(runner=fake(out)).run("p", {})["output"], {"a": 2})

    def test_usage_limit_raises(self):
        out = json.dumps({"is_error": True, "result": "Claude usage limit reached. Your limit will reset at 5pm"})
        with self.assertRaises(UsageLimitReached):
            ClaudeCodeBackend(runner=fake(out)).run("p", {})

    def test_other_limit_wordings_raise_usage_limit(self):
        for msg in ["5-hour limit reached \u2219 resets 3pm", "You've hit your limit \u00b7 resets 2am", "Weekly limit reached"]:
            out = json.dumps({"is_error": True, "result": msg})
            with self.assertRaises(UsageLimitReached, msg=msg):
                ClaudeCodeBackend(runner=fake(out)).run("p", {})

    def test_missing_cli_is_backend_error(self):
        def run(argv, **kw):
            raise FileNotFoundError("claude")
        with self.assertRaises(BackendError) as cm:
            ClaudeCodeBackend(runner=run).run("p", {})
        self.assertIn("not found", str(cm.exception))

    def test_nonzero_exit_or_garbage_raises_backend_error(self):
        with self.assertRaises(BackendError):
            ClaudeCodeBackend(runner=fake("oops", code=1)).run("p", {})
        with self.assertRaises(BackendError):
            ClaudeCodeBackend(runner=fake("not json")).run("p", {})

    def test_other_error_is_backend_error_not_usage_limit(self):
        out = json.dumps({"is_error": True, "result": "Something else broke"})
        with self.assertRaises(BackendError) as cm:
            ClaudeCodeBackend(runner=fake(out)).run("p", {})
        self.assertNotIsInstance(cm.exception, UsageLimitReached)

    def test_timeout_is_backend_error(self):
        def run(argv, **kw):
            raise subprocess.TimeoutExpired(argv, 600)
        with self.assertRaises(BackendError):
            ClaudeCodeBackend(runner=run).run("p", {})

    def test_command_line(self):
        calls = []
        ClaudeCodeBackend(runner=fake(OK, calls=calls)).run("PROMPT", {"type": "object"})
        argv = calls[0]
        self.assertEqual(argv[:3], ["claude", "-p", "PROMPT"])
        for flag in ["--output-format", "json", "--json-schema", "--allowedTools", "Read",
                     "--no-session-persistence", "--model", "opus",
                     "--tools", "--strict-mcp-config", "--disable-slash-commands", "--system-prompt"]:
            self.assertIn(flag, argv)
        self.assertEqual(json.loads(argv[argv.index("--json-schema") + 1]), {"type": "object"})
        self.assertEqual(argv[argv.index("--tools") + 1], "Read")  # only Read: keeps each call small


class Factory(unittest.TestCase):
    def test_claude_code(self):
        self.assertIsInstance(get_backend("claude-code", "opus"), ClaudeCodeBackend)

    def test_api_not_yet(self):
        with self.assertRaises(ValueError):
            get_backend("api", "opus")


class ConcernDict(unittest.TestCase):
    def test_to_dict(self):
        c = Concern("046560", "amount_mismatch", "differs", row="Visit", values=[[1], [2]])
        self.assertEqual(c.to_dict(), {"oid": "046560", "code": "amount_mismatch", "message": "differs",
                                       "row": "Visit", "values": [[1], [2]]})



class NetworkErrors(unittest.TestCase):
    def test_is_network_error(self):
        from backends import is_network_error
        for msg in ("API Error: Connection dropped (ECONNRESET).", "Can't reach the API server (ENOTFOUND)",
                    "connect ETIMEDOUT 1.2.3.4:443", "fetch failed: ECONNREFUSED"):
            self.assertTrue(is_network_error(msg), msg)
        for msg in ("x", "claude returned no structured output", "5-hour limit reached"):
            self.assertFalse(is_network_error(msg), msg)


if __name__ == "__main__":
    unittest.main()
