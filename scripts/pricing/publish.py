#!/usr/bin/env python3
"""
Publish the day's verified schedules, after a person has read the digest and said yes.

  python3 scripts/pricing/digest.py                          # what would be published, and what waits
  python3 scripts/pricing/publish.py --by <github-name> --dry-run
  python3 scripts/pricing/publish.py --by <github-name> [--states PA,NC]

For every state whose pricing/reviews/<ST>-verify.json isn't published yet, it approves the APPROVE and FIXED
drafts (review_method "verify"), and only those: CONTACT, SCHEMA_GAP, NEEDS_HUMAN and REJECT stay in
pricing/reviews/queue.md. A draft edited after verify.py checked it is held back. Then it validates every
published record, runs both test suites, commits, pushes (with retries) and confirms the deploy serves the new
record count. If a check or test fails, nothing is committed.
"""
import argparse
import json
import subprocess
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify  # noqa: E402
from review import approve  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PROJECT = "fqhc-finder"
TRAILER = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
PUSH_TRIES = 5
DEPLOY_POLLS = 20
DEPLOY_WAIT_S = 30


def plan(root: Path, states=None) -> list:
    """Per unpublished verified state: drafts to approve, and drafts held back because they changed since verify."""
    out = []
    for vf in sorted((root / "pricing" / "reviews").glob("*-verify.json")):
        v = json.loads(vf.read_text(encoding="utf-8"))
        st = v["state"]
        if v.get("published") or (states and st not in states):
            continue
        approve_, held = [], []
        for oid, r in sorted(v.get("results", {}).items()):
            if r.get("verdict") not in verify.PUBLISHABLE:
                continue
            path = root / "pricing" / "drafts" / f"{oid}.json"
            if not path.exists():
                continue  # published or rejected since
            if verify._sha(json.loads(path.read_text(encoding="utf-8"))) != r.get("draft_sha"):
                held.append((oid, "changed after verify; run verify.py again"))
                continue
            approve_.append(oid)
        reports = []
        if v.get("report"):
            rep = Path(v["report"])
            reports = [str(p) for p in (rep, rep.with_suffix(".md")) if (root / p).exists()]
        out.append({"state": st, "file": str(vf.relative_to(root)), "approve": approve_, "held": held,
                    "reports": reports})
    return [p for p in out if p["approve"] or p["held"]]


def run_cmd(argv, root=ROOT):
    p = subprocess.run(argv, cwd=root, capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def fetch_url(url: str) -> str:
    from discover import SSL_CTX  # macOS python.org builds lack CA certs; this context still verifies
    req = urllib.request.Request(url, headers={"User-Agent": "fqhc-finder-deploy-check/1.0"})  # CF 403s Python-urllib
    with urllib.request.urlopen(req, timeout=30, context=SSL_CTX) as r:
        return r.read().decode("utf-8")


def _message(root: Path, steps: list) -> Path:
    n = sum(len(s["approve"]) for s in steps)
    per = ", ".join(f"{s['state']} ({len(s['approve'])})" for s in steps)
    lines = [f"Pricing: {n} schedules for {per}, verified and approved in the daily batch", "",
             "Each draft was checked by verify.py (autofix plus one verifier check against its cached source,",
             "with the owner's standing rules) and approved by a person after reading the digest.", ""]
    for s in steps:
        lines.append(f"{s['state']}: {', '.join(s['approve'])}")
    lines += ["", TRAILER, ""]
    path = root / ".cache" / "pricing" / "publish_msg.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main(argv=None, root=ROOT, runner=None, fetch=fetch_url, sleep=time.sleep, today=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--by", required=True, help="your GitHub username: you read the digest and approve the batch")
    ap.add_argument("--states", help="comma-separated, e.g. PA,NC (default: every verified, unpublished state)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    runner = runner or (lambda cmd: run_cmd(cmd, root))
    today = today or date.today()
    states = [s.strip().upper() for s in a.states.split(",")] if a.states else None

    steps = plan(root, states)
    for s in steps:
        print(f"{s['state']}: {len(s['approve'])} to publish" +
              (f"; held back {', '.join(o for o, _ in s['held'])} (changed after verify)" if s["held"] else ""))
    steps = [s for s in steps if s["approve"]]
    if not steps:
        print("Nothing to publish.")
        return 0
    if a.dry_run:
        print(f"Dry run: would publish {sum(len(s['approve']) for s in steps)} schedules. Nothing changed.")
        return 0

    for s in steps:
        for oid in s["approve"]:
            approve(root, oid, a.by, method="verify", verify_file=s["file"], today=today)
        vf = root / s["file"]
        v = json.loads(vf.read_text(encoding="utf-8"))
        v["published"] = {"date": today.isoformat(), "by": a.by, "approved": s["approve"]}
        vf.write_text(json.dumps(v, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    verify.write_queue(root)

    checks = [["python3", "scripts/pricing/validate.py"],
              ["python3", "-m", "unittest", "discover", "tests"],
              ["node", "--test", "--test-concurrency=1"] + sorted(
                  str(p.relative_to(root)) for p in (root / "tests" / "functions").glob("*.test.mjs"))]
    for cmd in checks:
        code, out = runner(cmd)
        if code != 0:
            print(f"✗ {' '.join(cmd[:4])} failed; approvals are in the working tree but NOT committed.\n"
                  f"{out[-1500:]}")
            return 1
    print("✓ records valid, tests pass")

    paths = ["pricing/data", "pricing/reviews"] + [p for s in steps for p in s["reports"]]
    for cmd in (["git", "add"] + paths, ["git", "commit", "-q", "-F", str(_message(root, steps))]):
        code, out = runner(cmd)
        if code != 0:
            print(f"✗ {' '.join(cmd[:2])} failed: {out[-800:]}")
            return 1
    _, sha = runner(["git", "rev-parse", "--short", "HEAD"])
    sha = sha.strip()
    for i in range(PUSH_TRIES):
        code, out = runner(["git", "push", "origin", "main"])
        if code == 0:
            break
        sleep(5)
    else:
        print(f"✗ push failed {PUSH_TRIES} times; commit {sha} is local. {out[-500:]}")
        return 1
    print(f"✓ committed and pushed {sha}")

    url = None
    for _ in range(DEPLOY_POLLS):
        code, out = runner(["npx", "-y", "wrangler@4", "pages", "deployment", "list", "--project-name", PROJECT])
        line = next((ln for ln in out.splitlines() if sha and sha in ln), None)
        if line:
            url = next((w for w in line.replace("│", " ").split() if w.startswith("https://")
                        and w.endswith(".pages.dev")), None)
            break
        sleep(DEPLOY_WAIT_S)
    if not url:
        print(f"? deploy for {sha} not found yet; check later with wrangler pages deployment list")
        return 1
    want = len(list((root / "pricing" / "data").glob("*.json")))
    got = None
    for _ in range(10):
        try:
            got = len(json.loads(fetch(f"{url}/data/pricing.json")))
            break
        except Exception:  # the hash URL can 404 for a few seconds after the deploy appears
            sleep(15)
    if got != want:
        print(f"✗ deploy {url} serves {got} records; expected {want} (mismatch)")
        return 1
    n = sum(len(s["approve"]) for s in steps)
    print(f"✓ live: {url} serves {got} records ({n} new).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
