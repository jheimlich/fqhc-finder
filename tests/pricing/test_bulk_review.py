"""Option B review: sample the ready drafts, approve the sample one by one, then approve the rest in bulk."""
import contextlib
import copy
import io
import json
import tempfile
import unittest
from html import escape
from datetime import date
from pathlib import Path

from tests.pricing import _paths  # noqa: F401
from tests.pricing.fixtures import VERIFIED_046560
import review
from validate import check

TODAY = date(2026, 12, 12)


def draft(oid):
    rec = copy.deepcopy(VERIFIED_046560)
    for k in ("verified_by", "verified_on", "revised", "revision_note"):
        rec.pop(k, None)
    rec.update(oid=oid, organization=f"Org {oid}", status="draft")
    return rec


class Tree:
    """A throwaway repo tree: drafts, a report for state ZZ, and a cached source document."""

    def __init__(self, clean=("100001", "100002", "100003", "100004", "100005"), concerns=("200001",)):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "pricing" / "drafts").mkdir(parents=True)
        (self.root / "pricing" / "data").mkdir(parents=True)
        (self.root / "pricing" / "reports").mkdir(parents=True)
        results = []
        for oid in clean:
            self.write_draft(oid)
            results.append({"oid": oid, "organization": f"Org {oid}", "status": "clean", "concerns": [],
                            "draft_path": f"pricing/drafts/{oid}.json"})
        for oid in concerns:
            self.write_draft(oid)
            results.append({"oid": oid, "organization": f"Org {oid}", "status": "concerns",
                            "concerns": [{"oid": oid, "code": "fpg_year_behind",
                                          "message": "Uses 2024 poverty guidelines; 2026 guidelines are out."}],
                            "draft_path": f"pricing/drafts/{oid}.json"})
        results.append({"oid": "300001", "organization": "No doc", "status": "no_document", "concerns": [],
                        "draft_path": None})
        self.report = {"scope": "ZZ", "date": "2026-12-11", "results": results}
        (self.root / "pricing" / "reports" / "2026-12-11-ZZ.json").write_text(json.dumps(self.report))
        # an older report must be ignored
        (self.root / "pricing" / "reports" / "2026-12-01-ZZ.json").write_text(
            json.dumps({"scope": "ZZ", "date": "2026-12-01", "results": []}))
        cdir = self.root / ".cache" / "pricing" / "candidates"
        cdir.mkdir(parents=True)
        (cdir / "200001.json").write_text(json.dumps(
            {"docs": [{"url": "https://e.org/fees.pdf", "file": ".cache/pricing/docs/200001/abc.pdf"}]}))

    def write_draft(self, oid):
        (self.root / "pricing" / "drafts" / f"{oid}.json").write_text(json.dumps(draft(oid)))

    def published(self, oid):
        p = self.root / "pricing" / "data" / f"{oid}.json"
        return json.loads(p.read_text()) if p.exists() else None

    def close(self):
        self.tmp.cleanup()


def quiet(fn, *a, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


class Sample(unittest.TestCase):
    def setUp(self):
        self.t = Tree()
        self.addCleanup(self.t.close)

    def test_sample_is_drawn_from_the_ready_group_and_saved(self):
        s = quiet(review.make_sample, self.t.root, "ZZ", rate=0.1, seed=7, today=TODAY)
        self.assertEqual(s["ready"], ["100001", "100002", "100003", "100004", "100005"])
        self.assertEqual(len(s["oids"]), 2)  # ceil(0.5) = 1, but at least 2
        self.assertTrue(set(s["oids"]) <= set(s["ready"]))
        self.assertEqual(s["seed"], 7)
        self.assertEqual(s["date"], "2026-12-12")
        self.assertEqual(s["report"], "pricing/reports/2026-12-11-ZZ.json")
        saved = json.loads((self.t.root / "pricing" / "reviews" / "ZZ-sample.json").read_text())
        self.assertEqual(saved, s)

    def test_sample_size_is_ceil_of_rate(self):
        s = quiet(review.make_sample, self.t.root, "ZZ", rate=0.5, seed=1, today=TODAY)
        self.assertEqual(len(s["oids"]), 3)

    def test_small_ready_group_is_sampled_whole(self):
        t = Tree(clean=("100001", "100002"))
        self.addCleanup(t.close)
        s = quiet(review.make_sample, t.root, "ZZ", rate=0.1, seed=1, today=TODAY)
        self.assertEqual(sorted(s["oids"]), ["100001", "100002"])

    def test_rerun_does_not_reroll(self):
        first = quiet(review.make_sample, self.t.root, "ZZ", rate=0.1, seed=1, today=TODAY)
        again = quiet(review.make_sample, self.t.root, "ZZ", rate=0.1, seed=99, today=TODAY)
        self.assertEqual(again["oids"], first["oids"])
        self.assertEqual(again["seed"], 1)

    def test_resample_is_recorded(self):
        first = quiet(review.make_sample, self.t.root, "ZZ", rate=0.1, seed=1, today=TODAY)
        new = quiet(review.make_sample, self.t.root, "ZZ", rate=0.1, seed=2, resample=True, today=TODAY)
        self.assertEqual(new["seed"], 2)
        self.assertEqual(new["previous"][-1]["oids"], first["oids"])
        self.assertEqual(new["previous"][-1]["seed"], 1)

    def test_no_report_is_an_error(self):
        with self.assertRaises(SystemExit):
            quiet(review.make_sample, self.t.root, "QQ", rate=0.1, seed=1, today=TODAY)


class ApproveReady(unittest.TestCase):
    def setUp(self):
        self.t = Tree()
        self.addCleanup(self.t.close)
        self.s = quiet(review.make_sample, self.t.root, "ZZ", rate=0.1, seed=3, today=TODAY)

    def approve_sample(self):
        for oid in self.s["oids"]:
            quiet(review.approve, self.t.root, oid, "checker", today=TODAY)

    def test_refuses_without_a_sample(self):
        t = Tree()
        self.addCleanup(t.close)
        with self.assertRaises(SystemExit):
            quiet(review.approve_ready, t.root, "ZZ", "checker", today=TODAY)

    def test_refuses_until_every_sampled_draft_is_approved(self):
        quiet(review.approve, self.t.root, self.s["oids"][0], "checker", today=TODAY)
        with self.assertRaises(SystemExit):
            quiet(review.approve_ready, self.t.root, "ZZ", "checker", today=TODAY)
        rest = set(self.s["ready"]) - set(self.s["oids"])
        self.assertTrue(all(self.t.published(o) is None for o in rest))

    def test_refuses_when_a_sampled_draft_was_rejected(self):
        for oid in self.s["oids"][1:]:
            quiet(review.approve, self.t.root, oid, "checker", today=TODAY)
        quiet(review.reject, self.t.root, self.s["oids"][0], "fee row wrong", today=TODAY)
        with self.assertRaises(SystemExit):
            quiet(review.approve_ready, self.t.root, "ZZ", "checker", today=TODAY)

    def test_approves_the_rest_of_the_ready_group_and_marks_the_method(self):
        self.approve_sample()
        quiet(review.approve_ready, self.t.root, "ZZ", "checker", today=TODAY)
        for oid in self.s["ready"]:
            rec = self.t.published(oid)
            self.assertIsNotNone(rec, oid)
            self.assertEqual(rec["status"], "verified")
            self.assertEqual(rec["verified_by"], "checker")
            self.assertEqual(check(rec, published=True), [])
            if oid in self.s["oids"]:
                self.assertEqual(rec["review_method"], "individual")
                self.assertNotIn("review_sample", rec)
            else:
                self.assertEqual(rec["review_method"], "sample")
                self.assertEqual(rec["review_sample"], "pricing/reviews/ZZ-sample.json")
            self.assertFalse((self.t.root / "pricing" / "drafts" / f"{oid}.json").exists())

    def test_never_touches_concern_drafts(self):
        self.approve_sample()
        quiet(review.approve_ready, self.t.root, "ZZ", "checker", today=TODAY)
        self.assertIsNone(self.t.published("200001"))
        self.assertTrue((self.t.root / "pricing" / "drafts" / "200001.json").exists())

    def test_refuses_when_the_report_changed_after_sampling(self):
        self.approve_sample()
        rep = copy.deepcopy(self.t.report)
        rep["results"].append({"oid": "100009", "organization": "New", "status": "clean", "concerns": [],
                               "draft_path": "pricing/drafts/100009.json"})
        self.t.write_draft("100009")
        (self.t.root / "pricing" / "reports" / "2026-12-12-ZZ.json").write_text(json.dumps(rep))
        with self.assertRaises(SystemExit):
            quiet(review.approve_ready, self.t.root, "ZZ", "checker", today=TODAY)

    def test_rejected_unsampled_draft_is_skipped(self):
        rest = sorted(set(self.s["ready"]) - set(self.s["oids"]))
        self.approve_sample()
        quiet(review.reject, self.t.root, rest[0], "looked wrong", today=TODAY)
        quiet(review.approve_ready, self.t.root, "ZZ", "checker", today=TODAY)
        self.assertIsNone(self.t.published(rest[0]))
        self.assertIsNotNone(self.t.published(rest[1]))


class Reject(unittest.TestCase):
    def test_moves_the_draft_and_records_the_reason(self):
        t = Tree()
        self.addCleanup(t.close)
        quiet(review.reject, t.root, "100001", "dental row misread", today=TODAY)
        self.assertFalse((t.root / "pricing" / "drafts" / "100001.json").exists())
        saved = json.loads((t.root / "pricing" / "rejected" / "100001.json").read_text())
        self.assertEqual(saved["reason"], "dental row misread")
        self.assertEqual(saved["rejected_on"], "2026-12-12")
        self.assertEqual(saved["record"]["oid"], "100001")

    def test_reason_is_required(self):
        t = Tree()
        self.addCleanup(t.close)
        with self.assertRaises(SystemExit):
            quiet(review.reject, t.root, "100001", "  ", today=TODAY)


class Validate(unittest.TestCase):
    def rec(self, **kw):
        r = copy.deepcopy(VERIFIED_046560)
        r.update(kw)
        return r

    def test_review_method_values(self):
        self.assertEqual(check(self.rec(review_method="individual"), published=True), [])
        self.assertEqual(check(self.rec(review_method="sample", review_sample="pricing/reviews/KY-sample.json"),
                               published=True), [])
        self.assertTrue(check(self.rec(review_method="vibes"), published=True))

    def test_sample_method_needs_the_sample_file(self):
        self.assertTrue(check(self.rec(review_method="sample"), published=True))

    def test_verify_method_needs_the_verify_file(self):
        """Approved in the daily batch after verify.py checked it: the record names the verify file."""
        self.assertEqual(check(self.rec(review_method="verify", review_verify="pricing/reviews/PA-verify.json"),
                               published=True), [])
        self.assertTrue(check(self.rec(review_method="verify"), published=True))


class Html(unittest.TestCase):
    def test_page_lists_sample_then_concerns_with_commands(self):
        t = Tree()
        self.addCleanup(t.close)
        s = quiet(review.make_sample, t.root, "ZZ", rate=0.1, seed=3, today=TODAY)
        path = quiet(review.render_html, t.root, "ZZ")
        self.assertEqual(path, t.root / ".cache" / "pricing" / "review_ZZ.html")
        html = path.read_text()
        first_sample = html.index(f"Org {s['oids'][0]}")
        self.assertLess(first_sample, html.index("Org 200001"))
        self.assertIn("Uses 2024 poverty guidelines", html)
        self.assertIn(f"review.py {s['oids'][0]} --approve --by", html)
        self.assertIn("review.py --reject 200001 --why", html)
        self.assertIn(str(t.root / ".cache/pricing/docs/200001/abc.pdf"), html)
        self.assertIn('href="' + escape(VERIFIED_046560["source_url"]), html)
        self.assertNotIn("<script", html)
        unsampled = sorted(set(s["ready"]) - set(s["oids"]))[0]
        self.assertNotIn(f"Org {unsampled}<", html)

    def test_concern_without_a_draft_is_explained(self):
        t = Tree()
        self.addCleanup(t.close)
        (t.root / "pricing" / "drafts" / "200001.json").unlink()
        html = quiet(review.render_html, t.root, "ZZ").read_text()
        self.assertIn("No draft was written", html)
        self.assertIn("Org 200001", html)
        self.assertIn("Uses 2024 poverty guidelines", html)

    def test_text_is_escaped(self):
        t = Tree()
        self.addCleanup(t.close)
        rec = draft("200001")
        rec["organization"] = "A <b>&</b> B"
        (t.root / "pricing" / "drafts" / "200001.json").write_text(json.dumps(rec))
        quiet(review.make_sample, t.root, "ZZ", rate=0.1, seed=3, today=TODAY)
        html = quiet(review.render_html, t.root, "ZZ").read_text()
        self.assertIn("A &lt;b&gt;&amp;&lt;/b&gt; B", html)


if __name__ == "__main__":
    unittest.main()
