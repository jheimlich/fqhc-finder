import contextlib
import copy
import io
import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from tests.pricing import _paths  # noqa: F401
from tests.pricing._paths import ROOT
from tests.pricing.fixtures import DOC_URL, VERIFIED_046560, pass_output
import transcribe
from backends import BackendError, UsageLimitReached

TODAY = date(2026, 12, 8)


class FakeBackend:
    """Returns queued pass outputs; raises UsageLimitReached on call number `limit_at` (1-based)."""
    def __init__(self, outputs, limit_at=None):
        self.outputs, self.limit_at, self.calls = list(outputs), limit_at, 0

    def run(self, prompt, schema):
        self.calls += 1
        if self.limit_at == self.calls:
            raise UsageLimitReached("Claude usage limit reached")
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return {"output": out, "cost_usd": 0.05}


def cand(oid="046560", docs=True, org="HARDIN COUNTY REGIONAL HEALTH CENTER"):
    return {"oid": oid, "organization": org, "state": "TN", "websites": ["https://www.lifespanhealth.com"],
            "candidates": [{"url": DOC_URL, "kind": "pdf", "via": "https://www.lifespanhealth.com/billing-information/", "score": 12}],
            "docs": [{"url": DOC_URL, "file": f".cache/pricing/docs/{oid}/a.pdf", "bytes": 4}] if docs else []}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "pricing" / "drafts").mkdir(parents=True)
        (self.tmp / "pricing" / "data").mkdir(parents=True)
        (self.tmp / "pricing" / "reports").mkdir(parents=True)
        shutil.copy(ROOT / "pricing" / "fpg.json", self.tmp / "pricing" / "fpg.json")
        self.cands = self.tmp / ".cache" / "pricing" / "candidates"
        self.cands.mkdir(parents=True)
        for oid in ("046560", "999999", "888888"):
            d = self.tmp / ".cache" / "pricing" / "docs" / oid
            d.mkdir(parents=True)
            (d / "a.pdf").write_bytes(b"%PDF")
        self._root, self._gb = transcribe.ROOT, transcribe.get_backend
        transcribe.ROOT = self.tmp
        self.run_dir = self.tmp / ".cache" / "pricing" / "runs" / "t"
        self.run_dir.mkdir(parents=True)

    def tearDown(self):
        transcribe.ROOT, transcribe.get_backend = self._root, self._gb
        shutil.rmtree(self.tmp)

    def write_cand(self, c):
        (self.cands / f"{c['oid']}.json").write_text(json.dumps(c))


class ProcessOrg(Base):
    def test_clean_org_writes_draft(self):
        r = transcribe.process_org(cand(), FakeBackend([pass_output(), pass_output()]), self.run_dir, TODAY)
        self.assertEqual((r["status"], r["concerns"]), ("clean", []))
        draft = json.loads((self.tmp / "pricing" / "drafts" / "046560.json").read_text())
        self.assertEqual(draft["status"], "draft")
        self.assertEqual(draft["source_url"], DOC_URL)
        self.assertEqual(draft["source_kind"], "center_site")
        self.assertEqual(draft["found_on"], "https://www.lifespanhealth.com/billing-information/")
        self.assertEqual(len(draft["source_sha256"]), 64)
        self.assertEqual(draft["extracted_by"], "claude-code:opus x2")
        self.assertEqual(r["headline"]["medical"], [36, 48, 60, 72])
        self.assertAlmostEqual(r["cost_usd"], 0.10)

    def test_disagreement_yields_concerns_and_still_writes_draft(self):
        b = pass_output()
        b["record"]["fees"][0]["amounts"][1] = 49
        r = transcribe.process_org(cand(), FakeBackend([pass_output(), b]), self.run_dir, TODAY)
        self.assertEqual(r["status"], "concerns")
        self.assertEqual([c.code for c in r["concerns"]], ["amount_mismatch"])
        self.assertTrue((self.tmp / "pricing" / "drafts" / "046560.json").exists())

    def test_no_pdf_is_no_document(self):
        fb = FakeBackend([])
        r = transcribe.process_org(cand(docs=False), fb, self.run_dir, TODAY)
        self.assertEqual(r["status"], "no_document")
        self.assertEqual(fb.calls, 0)

    def test_unchanged_published_record_writes_no_draft(self):
        (self.tmp / "pricing" / "data" / "046560.json").write_text(json.dumps(VERIFIED_046560))
        r = transcribe.process_org(cand(), FakeBackend([pass_output(), pass_output()]), self.run_dir, TODAY)
        self.assertEqual(r["status"], "unchanged")
        self.assertFalse((self.tmp / "pricing" / "drafts" / "046560.json").exists())

    def test_changed_published_record_flags_changes_published(self):
        pub = copy.deepcopy(VERIFIED_046560)
        pub["fees"][0]["amounts"] = [30, 40, 50, 60]
        (self.tmp / "pricing" / "data" / "046560.json").write_text(json.dumps(pub))
        r = transcribe.process_org(cand(), FakeBackend([pass_output(), pass_output()]), self.run_dir, TODAY)
        self.assertEqual(r["status"], "concerns")
        self.assertIn("changes_published", [c.code for c in r["concerns"]])
        self.assertTrue((self.tmp / "pricing" / "drafts" / "046560.json").exists())

    def test_malformed_model_record_is_invalid_record_concern_not_crash(self):
        bad = pass_output()
        bad["record"]["fees"][0]["amounts"] = [1, 2]
        bad["record"]["fees"][1]["service"] = "surgery"
        r = transcribe.process_org(cand(), FakeBackend([bad, copy.deepcopy(bad)]), self.run_dir, TODAY)
        self.assertEqual(r["status"], "concerns")
        self.assertIn("invalid_record", [c.code for c in r["concerns"]])
        self.assertFalse((self.tmp / "pricing" / "drafts" / "046560.json").exists())

    def test_structurally_broken_output_is_invalid_record(self):
        broken = {"record": {"fees": "nope", "tiers": None}, "review": {}}
        r = transcribe.process_org(cand(), FakeBackend([broken, broken]), self.run_dir, TODAY)
        self.assertEqual(r["status"], "concerns")
        self.assertIn("invalid_record", [c.code for c in r["concerns"]])

    def _bad(self, mutate):
        bad = pass_output()
        mutate(bad)
        return transcribe.process_org(cand(), FakeBackend([bad, copy.deepcopy(bad)]), self.run_dir, TODAY)

    def test_malformed_values_are_invalid_record_not_crash(self):
        cases = {
            "null tier": lambda p: p["record"]["tiers"][0].update(max_fpg=None),
            "primary without service": lambda p: p["record"]["fees"][0].pop("service"),
            "string fpg base": lambda p: p["review"].update(fpg_base_seen="15,960"),
            "scalar amounts": lambda p: p["record"]["fees"][2].update(amounts=5),
            "string amount": lambda p: p["record"]["fees"][2].update(amounts=["25", 31, 47, 59]),
        }
        for name, mutate in cases.items():
            with self.subTest(name):
                r = self._bad(mutate)
                self.assertEqual(r["status"], "concerns")
                self.assertIn("invalid_record", [c.code for c in r["concerns"]])
                self.assertFalse((self.tmp / "pricing" / "drafts" / "046560.json").exists())

    def test_stale_draft_removed_when_run_is_unchanged(self):
        (self.tmp / "pricing" / "data" / "046560.json").write_text(json.dumps(VERIFIED_046560))
        old = self.tmp / "pricing" / "drafts" / "046560.json"
        old.write_text("{}")
        r = transcribe.process_org(cand(), FakeBackend([pass_output(), pass_output()]), self.run_dir, TODAY)
        self.assertEqual(r["status"], "unchanged")
        self.assertFalse(old.exists())

    def test_stale_draft_removed_when_record_invalid(self):
        old = self.tmp / "pricing" / "drafts" / "046560.json"
        old.write_text("{}")
        self._bad(lambda p: p["record"]["fees"][0].update(amounts=[1, 2]))
        self.assertFalse(old.exists())

    def test_new_guideline_year_with_same_prices_is_not_unchanged(self):
        pub = copy.deepcopy(VERIFIED_046560)
        pub.update(fpg_year=2025, effective="2025-07-01")
        (self.tmp / "pricing" / "data" / "046560.json").write_text(json.dumps(pub))
        r = transcribe.process_org(cand(), FakeBackend([pass_output(), pass_output()]), self.run_dir, TODAY)
        self.assertEqual(r["status"], "concerns")
        self.assertIn("changes_published", [c.code for c in r["concerns"]])
        self.assertTrue((self.tmp / "pricing" / "drafts" / "046560.json").exists())

    def test_oid_and_org_come_from_candidates(self):
        p = pass_output(record_overrides={"oid": "WRONG", "organization": "Wrong Name"})
        r = transcribe.process_org(cand(), FakeBackend([p, copy.deepcopy(p)]), self.run_dir, TODAY)
        draft = json.loads((self.tmp / "pricing" / "drafts" / "046560.json").read_text())
        self.assertEqual(draft["oid"], "046560")
        self.assertEqual(draft["organization"], "Hardin County Regional Health Center")

    def test_backend_error_is_error_status(self):
        r = transcribe.process_org(cand(), FakeBackend([BackendError("boom")]), self.run_dir, TODAY)
        self.assertEqual(r["status"], "error")


class Main(Base):
    def setUp(self):
        super().setUp()
        self._quiet = contextlib.redirect_stdout(io.StringIO())
        self._quiet.__enter__()

    def tearDown(self):
        self._quiet.__exit__(None, None, None)
        super().tearDown()

    def test_usage_limit_mid_batch_returns_3_and_resume_skips_done_passes(self):
        self.write_cand(cand("046560"))
        self.write_cand(cand("999999", org="SECOND CENTER"))
        first = FakeBackend([pass_output(), pass_output(), pass_output()], limit_at=4)
        transcribe.get_backend = lambda name, model: first
        self.assertEqual(transcribe.main(["--state", "TN"]), 3)
        self.assertEqual(first.calls, 4)
        second = FakeBackend([pass_output()])
        transcribe.get_backend = lambda name, model: second
        self.assertEqual(transcribe.main(["--state", "TN"]), 0)
        self.assertEqual(second.calls, 1)  # only the missing pass 2 of the second org

    def test_unexpected_exception_is_error_and_batch_continues(self):
        self.write_cand(cand("046560"))
        self.write_cand(cand("999999", org="SECOND CENTER"))
        real = transcribe.process_org
        def flaky(c, *a, **k):
            if c["oid"] == "046560":
                raise RuntimeError("surprise")
            return real(c, *a, **k)
        transcribe.process_org = flaky
        try:
            transcribe.get_backend = lambda name, model: FakeBackend([pass_output(), pass_output()])
            self.assertEqual(transcribe.main(["--state", "TN"]), 0)
        finally:
            transcribe.process_org = real
        rep = json.loads(next((self.tmp / "pricing" / "reports").glob("*-TN.json")).read_text())
        self.assertEqual(sorted(r["status"] for r in rep["results"]), ["clean", "error"])

    def test_three_backend_errors_in_a_row_stop_with_3(self):
        for oid in ("046560", "999999", "888888"):
            self.write_cand(cand(oid, org=f"ORG {oid}"))
        transcribe.get_backend = lambda name, model: FakeBackend([BackendError("x")] * 6)
        self.assertEqual(transcribe.main(["--state", "TN"]), 3)

    def test_three_network_errors_in_a_row_stop_with_4(self):
        """A dropped connection is not a usage limit: exit 4 lets the sweep retry in minutes, not half an hour."""
        for oid in ("046560", "999999", "888888"):
            self.write_cand(cand(oid, org=f"ORG {oid}"))
        err = BackendError("claude error (exit 1): API Error: Connection dropped (ECONNRESET).")
        transcribe.get_backend = lambda name, model: FakeBackend([err] * 6)
        self.assertEqual(transcribe.main(["--state", "TN"]), 4)

    def test_no_document_org_does_not_stop_batch(self):
        self.write_cand(cand("888888", docs=False, org="NO DOCS"))
        self.write_cand(cand("046560"))
        transcribe.get_backend = lambda name, model: FakeBackend([pass_output(), pass_output()])
        self.assertEqual(transcribe.main(["--state", "TN"]), 0)
        rep = json.loads(next((self.tmp / "pricing" / "reports").glob("*-TN.json")).read_text())
        self.assertEqual(sorted(r["status"] for r in rep["results"]), ["clean", "no_document"])


if __name__ == "__main__":
    unittest.main()


class NotSchedule(Base):
    def test_not_schedule_both_passes(self):
        c = cand()
        self.write_cand(c)
        (self.tmp / "pricing" / "drafts" / "046560.json").write_text("{}")
        no = pass_output({"tiers": [{"max_fpg": None}]}, {"is_schedule": False})
        r = transcribe.process_org(c, FakeBackend([no, copy.deepcopy(no)]), self.run_dir, TODAY)
        self.assertEqual(r["status"], "not_schedule")
        self.assertFalse((self.tmp / "pricing" / "drafts" / "046560.json").exists())
        self.assertEqual(json.loads((self.cands / "046560.json").read_text())["not_schedule"], [DOC_URL])

    def test_not_schedule_one_pass_is_concern(self):
        r = transcribe.process_org(cand(), FakeBackend([pass_output(review_overrides={"is_schedule": False}),
                                                        pass_output()]), self.run_dir, TODAY)
        self.assertEqual(r["status"], "concerns")
        self.assertIn("maybe_not_schedule", [c.code for c in r["concerns"]])

    def test_missing_is_schedule_counts_true(self):
        r = transcribe.process_org(cand(), FakeBackend([pass_output(), pass_output()]), self.run_dir, TODAY)
        self.assertEqual(r["status"], "clean")

    def test_new_documents_invalidate_cached_passes(self):
        c = cand()
        self.write_cand(c)
        no = pass_output(review_overrides={"is_schedule": False})
        transcribe.process_org(c, FakeBackend([no, copy.deepcopy(no)]), self.run_dir, TODAY)
        c["docs"].append({"url": "https://www.lifespanhealth.com/new.pdf", "file": ".cache/pricing/docs/046560/a.pdf",
                          "bytes": 4})
        b = FakeBackend([pass_output(), pass_output()])
        r = transcribe.process_org(c, b, self.run_dir, TODAY)
        self.assertEqual(b.calls, 2)
        self.assertEqual(r["status"], "clean")

    def test_report_has_not_schedule_section(self):
        from report import write_report
        r = {"oid": "1", "organization": "X", "status": "not_schedule", "concerns": [], "draft_path": None,
             "cost_usd": 0.1, "headline": {}}
        md, _ = write_report("T", [r], self.tmp / "pricing" / "reports", TODAY)
        self.assertIn("Not a price schedule", md.read_text())


class DocsFor(unittest.TestCase):
    def test_agent_doc_uses_its_own_found_on(self):
        c = {"candidates": [], "docs": [{"url": "https://cdn.x/s.pdf", "file": "f", "via": "agent",
                                         "found_on": "https://a.org/billing"}]}
        self.assertEqual(transcribe.docs_for(c)[0]["found_on"], "https://a.org/billing")
