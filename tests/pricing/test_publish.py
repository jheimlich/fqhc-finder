"""publish.py: the once-a-day step after a person says yes. Approves the APPROVE/FIXED drafts of every verified,
unpublished state (and nothing else), checks, tests, commits, pushes and confirms the deploy. digest.py prints
the summary the person reads before saying yes."""
import contextlib
import copy
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from tests.pricing import _paths  # noqa: F401
from tests.pricing.fixtures import VERIFIED_046560
import digest
import publish
import verify
from validate import check

TODAY = date(2026, 12, 16)
SHA = "abc1234"


def draft(oid):
    rec = copy.deepcopy(VERIFIED_046560)
    for k in ("verified_by", "verified_on", "revised", "revision_note", "review_method", "review_sample"):
        rec.pop(k, None)
    rec.update(oid=oid, organization=f"Org {oid}", status="draft")
    return rec


class FakeRunner:
    """Records commands; scripted exit codes by the command's first words."""

    def __init__(self, fail=None, deploy_count=None):
        self.calls = []
        self.fail = dict(fail or {})
        self.deploy_count = deploy_count

    def __call__(self, argv):
        self.calls.append(argv)
        key = " ".join(argv[:2])
        n = self.fail.get(key, 0)
        if n:
            self.fail[key] = n - 1
            return 1, f"{key} failed"
        if argv[:2] == ["git", "rev-parse"]:
            return 0, SHA + "\n"
        if "deployment" in argv:
            return 0, f"│ id │ Production │ main │ {SHA} │ https://deadbeef.fqhc-finder.pages.dev │ just now │\n"
        return 0, "ok"


class Tree:
    """Two verified states: ZZ (two publishable, one CONTACT, one NEEDS_HUMAN) and YY (one FIXED); XX published."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for d in ("drafts", "data", "reports", "reviews", "rejected"):
            (self.root / "pricing" / d).mkdir(parents=True)
        (self.root / "pricing" / "data" / "046560.json").write_text(json.dumps(VERIFIED_046560))
        self.state("ZZ", {"100001": "APPROVE", "100002": "FIXED", "100003": "CONTACT", "100004": "NEEDS_HUMAN"})
        self.state("YY", {"200001": "FIXED"})
        self.state("XX", {"300001": "APPROVE"}, published={"date": "2026-12-15", "by": "someone"})

    def state(self, st, verdicts, published=None):
        results = {}
        for oid, v in verdicts.items():
            rec = draft(oid)
            (self.root / "pricing" / "drafts" / f"{oid}.json").write_text(json.dumps(rec))
            results[oid] = {"oid": oid, "organization": f"Org {oid}", "verdict": v, "reason": f"{v} reason",
                            "autofixes": ["tier 4 upper bound 199% -> 200%"] if v == "FIXED" else [],
                            "fixes": [], "notes": "", "triage": f".cache/pricing/triage_{st}/{oid}.md",
                            "draft_sha": verify._sha(rec), "ask": "income ranges" if v == "CONTACT" else ""}
        for ext in ("json", "md"):
            (self.root / "pricing" / "reports" / f"2026-12-15-{st}.{ext}").write_text("{}")
        (self.root / "pricing" / "reviews" / f"{st}-verify.json").write_text(json.dumps(
            {"state": st, "date": "2026-12-15", "model": "opus", "report": f"pricing/reports/2026-12-15-{st}.json",
             "published": published, "results": results}))

    def run(self, *args, runner=None, fetch=None):
        runner = runner or FakeRunner()
        fetch = fetch or (lambda url: json.dumps([{}] * len(list((self.root / "pricing" / "data").glob("*.json")))))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = publish.main(list(args), root=self.root, runner=runner, fetch=fetch, sleep=lambda s: None,
                                today=TODAY)
        return code, buf.getvalue(), runner

    def data(self, oid):
        p = self.root / "pricing" / "data" / f"{oid}.json"
        return json.loads(p.read_text()) if p.exists() else None

    def verify_file(self, st):
        return json.loads((self.root / "pricing" / "reviews" / f"{st}-verify.json").read_text())

    def close(self):
        self.tmp.cleanup()


class Base(unittest.TestCase):
    def setUp(self):
        self.t = Tree()
        self.addCleanup(self.t.close)


class Plan(Base):
    def test_plan_takes_only_publishable_drafts_of_unpublished_states(self):
        p = publish.plan(self.t.root)
        self.assertEqual({s["state"]: s["approve"] for s in p}, {"YY": ["200001"], "ZZ": ["100001", "100002"]})

    def test_states_filter(self):
        self.assertEqual([s["state"] for s in publish.plan(self.t.root, ["YY"])], ["YY"])

    def test_draft_changed_after_verify_is_held_back(self):
        rec = draft("100001")
        rec["notes"] = "edited by hand after verify"
        (self.t.root / "pricing" / "drafts" / "100001.json").write_text(json.dumps(rec))
        zz = next(s for s in publish.plan(self.t.root) if s["state"] == "ZZ")
        self.assertEqual(zz["approve"], ["100002"])
        self.assertEqual([o for o, _ in zz["held"]], ["100001"])

    def test_dry_run_changes_nothing(self):
        code, out, runner = self.t.run("--by", "jheimlich", "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(runner.calls, [])
        self.assertIsNone(self.t.data("100001"))
        self.assertIn("ZZ", out)
        self.assertIn("2", out)

    def test_by_is_required(self):
        with self.assertRaises(SystemExit):
            self.t.run()


class Publish(Base):
    def test_approves_checks_commits_pushes_and_confirms(self):
        code, out, runner = self.t.run("--by", "jheimlich")
        self.assertEqual(code, 0, out)
        for oid in ("100001", "100002", "200001"):
            rec = self.t.data(oid)
            self.assertEqual(rec["status"], "verified")
            self.assertEqual(rec["verified_by"], "jheimlich")
            self.assertEqual(rec["review_method"], "verify")
            self.assertTrue(rec["review_verify"].endswith("-verify.json"))
            self.assertEqual(check(rec, published=True), [])
        for oid in ("100003", "100004"):  # CONTACT and NEEDS_HUMAN are never touched
            self.assertIsNone(self.t.data(oid))
            self.assertTrue((self.t.root / "pricing" / "drafts" / f"{oid}.json").exists())
        self.assertIsNone(self.t.data("300001"))  # XX was already published
        pub = self.t.verify_file("ZZ")["published"]
        self.assertEqual((pub["by"], pub["date"], pub["approved"]), ("jheimlich", "2026-12-16", ["100001", "100002"]))
        firsts = [" ".join(c[:2]) for c in runner.calls]
        order = [firsts.index(x) for x in ("python3 scripts/pricing/validate.py", "python3 -m", "node --test",
                                           "git add", "git commit", "git push")]
        self.assertEqual(order, sorted(order))
        commit = next(c for c in runner.calls if c[:2] == ["git", "commit"])
        msg = Path(commit[commit.index("-F") + 1]).read_text()
        self.assertIn("3 schedules", msg)
        self.assertIn("ZZ (2)", msg)
        self.assertIn("Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>", msg)
        add = next(c for c in runner.calls if c[:2] == ["git", "add"])
        self.assertIn("pricing/data", add)
        self.assertIn("pricing/reviews", add)
        self.assertIn("pricing/reports/2026-12-15-ZZ.md", add)
        self.assertIn("https://deadbeef.fqhc-finder.pages.dev", out)
        self.assertIn("live", out.lower())

    def test_failing_tests_stop_before_the_commit(self):
        code, out, runner = self.t.run("--by", "jheimlich", runner=FakeRunner(fail={"python3 -m": 1}))
        self.assertNotEqual(code, 0)
        self.assertFalse(any(c[:2] == ["git", "commit"] for c in runner.calls))
        self.assertIn("not committed", out.lower())

    def test_push_is_retried(self):
        code, out, runner = self.t.run("--by", "jheimlich", runner=FakeRunner(fail={"git push": 2}))
        self.assertEqual(code, 0, out)
        self.assertEqual(sum(1 for c in runner.calls if c[:2] == ["git", "push"]), 3)

    def test_live_count_mismatch_is_reported(self):
        code, out, _ = self.t.run("--by", "jheimlich", fetch=lambda url: json.dumps([{}]))
        self.assertNotEqual(code, 0)
        self.assertIn("mismatch", out.lower())

    def test_nothing_to_publish(self):
        self.t.run("--by", "jheimlich")
        code, out, runner = self.t.run("--by", "jheimlich")
        self.assertEqual(code, 0)
        self.assertIn("nothing to publish", out.lower())
        self.assertFalse(any(c[:2] == ["git", "commit"] for c in runner.calls))

    def test_queue_is_rewritten_and_keeps_open_items(self):
        self.t.run("--by", "jheimlich")
        q = (self.t.root / "pricing" / "reviews" / "queue.md").read_text()
        self.assertIn("100003", q)
        self.assertIn("100004", q)
        self.assertNotIn("100001", q)


class Digest(Base):
    def test_summary_counts_fixes_and_queue(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            digest.main([], root=self.t.root)
        out = buf.getvalue()
        self.assertIn("ZZ", out)
        self.assertIn("YY", out)
        self.assertNotIn("XX", out)  # already published
        self.assertIn("ready to publish: 3", out.lower())
        self.assertIn("199% -> 200%", out)
        self.assertIn("100003", out)  # contact item
        self.assertIn("publish.py --by", out)


if __name__ == "__main__":
    unittest.main()


class FetchTest(unittest.TestCase):
    def test_live_check_uses_the_verified_ssl_context_that_works_on_macos(self):
        # python.org builds on macOS ship without CA certs: a bare urlopen fails CERTIFICATE_VERIFY_FAILED and the
        # live check reports "serves None records" even when the deploy is fine.
        import discover
        from unittest import mock
        seen = {}

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake(req, timeout=None, context=None):
            seen["context"] = context
            seen["ua"] = req.get_header("User-agent") if hasattr(req, "get_header") else None
            return Resp(b"{}")
        with mock.patch("urllib.request.urlopen", fake):
            self.assertEqual(publish.fetch_url("https://example.invalid/data/pricing.json"), "{}")
        self.assertIs(seen["context"], discover.SSL_CTX)
        # Cloudflare answers 403 to the default Python-urllib agent.
        self.assertTrue(seen["ua"] and "Python-urllib" not in seen["ua"])
