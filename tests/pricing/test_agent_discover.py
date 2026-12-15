import contextlib
import io
import json
import shutil
import tempfile
import unittest
import urllib.error
from datetime import date
from pathlib import Path

from tests.pricing import _paths  # noqa: F401
import agent_discover
import register
from backends import BackendError, UsageLimitReached

TODAY = date(2026, 12, 9)
PDF = b"%PDF-1.4\n" + b"x" * 400


class FakeBackend:
    def __init__(self, outputs, limit_at=None):
        self.outputs, self.limit_at, self.calls, self.prompts = list(outputs), limit_at, 0, []

    def run(self, prompt, schema):
        self.calls += 1
        self.prompts.append(prompt)
        if self.limit_at == self.calls:
            raise UsageLimitReached("Claude usage limit reached")
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return {"output": out, "cost_usd": 0.02}


def agent_out(docs=(), outcome="found", site=None, notes=""):
    return {"documents": [{"url": u, "found_on": f, "what": "sliding fee schedule"} for u, f in docs],
            "current_website": site, "outcome": outcome, "notes": notes}


def fetch_factory(pages=None):
    pages = pages or {}

    def factory():
        def fetch(url):
            v = pages.get(url.split("#")[0], b"<html><title>Home</title></html>")
            if isinstance(v, Exception):
                raise v
            return url, "application/pdf" if v.startswith(b"%PDF") else "text/html", v
        return fetch
    return factory


def cand(oid="0001", docs=()):
    return {"oid": oid, "organization": "LAUREL HEALTH", "state": "KY", "websites": ["https://www.laurel.org"],
            "candidates": [{"url": "https://www.laurel.org/billing", "score": 12, "kind": "page"},
                           {"url": "https://www.laurel.org/about", "score": 2, "kind": "page"}],
            "docs": list(docs), "errors": []}


class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._old = (agent_discover.ROOT, register.ROOT)
        agent_discover.ROOT = register.ROOT = self.tmp
        (self.tmp / ".cache" / "pricing" / "candidates").mkdir(parents=True)
        (self.tmp / "pricing" / "reports").mkdir(parents=True)

    def tearDown(self):
        agent_discover.ROOT, register.ROOT = self._old
        shutil.rmtree(self.tmp)

    def write_cand(self, c):
        (self.tmp / ".cache" / "pricing" / "candidates" / f"{c['oid']}.json").write_text(json.dumps(c))

    def read_cand(self, oid):
        return json.loads((self.tmp / ".cache" / "pricing" / "candidates" / f"{oid}.json").read_text())


class ProcessOrg(Temp):
    def test_found_doc_registered_and_merged(self):
        c = cand()
        self.write_cand(c)
        url = "https://www.laurel.org/files/sliding-fee-2026.pdf"
        r = agent_discover.process_org(c, FakeBackend([agent_out([(url, "https://www.laurel.org/billing")])]),
                                       fetch_factory({url: PDF}), TODAY)
        self.assertEqual(r["outcome"], "found")
        doc = self.read_cand("0001")["docs"][0]
        self.assertEqual((doc["url"], doc["via"], doc["found_on"]), (url, "agent", "https://www.laurel.org/billing"))
        self.assertTrue((self.tmp / doc["file"]).exists())
        saved = json.loads((self.tmp / ".cache" / "pricing" / "discovery" / "0001.json").read_text())
        self.assertEqual(saved["outcome"], "found")

    def test_offsite_doc_rejected(self):
        c = cand()
        self.write_cand(c)
        r = agent_discover.process_org(c, FakeBackend([agent_out([("https://clinicdirectory.example/laurel.pdf", None)])]),
                                       fetch_factory(), TODAY)
        self.assertEqual(r["outcome"], "not_found")
        self.assertEqual(r["rejected"][0]["why"], "off_domain")
        self.assertIn("found_on", r["rejected"][0])
        self.assertEqual(self.read_cand("0001")["docs"], [])

    def test_blocked_download_is_blocked(self):
        c = cand()
        self.write_cand(c)
        url = "https://www.laurel.org/s.pdf"
        err = urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
        r = agent_discover.process_org(c, FakeBackend([agent_out([(url, None)])]), fetch_factory({url: err}), TODAY)
        self.assertEqual(r["outcome"], "blocked")
        self.assertEqual(r["rejected"][0]["why"], "blocked")

    def test_error_page_rejected_not_found(self):
        c = cand()
        self.write_cand(c)
        url = "https://www.laurel.org/s.pdf"
        page = b"<html><title>Page Not Found</title>" + b"x" * 500 + b"</html>"
        r = agent_discover.process_org(c, FakeBackend([agent_out([(url, None)])]), fetch_factory({url: page}), TODAY)
        self.assertEqual(r["outcome"], "not_found")
        self.assertEqual(r["rejected"][0]["why"], "not_a_document")

    def test_agent_reason_kept_when_nothing_proposed(self):
        c = cand()
        self.write_cand(c)
        r = agent_discover.process_org(c, FakeBackend([agent_out([], "policy_only", notes="policy page only")]),
                                       fetch_factory(), TODAY)
        self.assertEqual((r["outcome"], r["notes"]), ("policy_only", "policy page only"))

    def test_malformed_agent_output_is_error(self):
        c = cand()
        self.write_cand(c)
        for out in [{"documents": []}, {"outcome": "found", "documents": "x"}, {"outcome": "maybe", "documents": []},
                    {"outcome": "found", "documents": [None, {"url": 5}]}]:
            r = agent_discover.process_org(c, FakeBackend([out]), fetch_factory(), TODAY)
            self.assertIn(r["outcome"], ("error", "not_found"), out)
            self.assertEqual(self.read_cand("0001")["docs"], [])
        r = agent_discover.process_org(c, FakeBackend([{"documents": []}]), fetch_factory(), TODAY)
        self.assertEqual(r["outcome"], "error")

    def test_backend_error_is_error(self):
        c = cand()
        r = agent_discover.process_org(c, FakeBackend([BackendError("boom")]), fetch_factory(), TODAY)
        self.assertEqual(r["outcome"], "error")

    def test_non_http_found_on_dropped(self):
        c = cand()
        self.write_cand(c)
        url = "https://www.laurel.org/s.pdf"
        r = agent_discover.process_org(c, FakeBackend([agent_out([(url, "file:///etc/passwd")])]),
                                       fetch_factory({url: PDF}), TODAY)
        self.assertEqual(r["outcome"], "found")
        self.assertIsNone(self.read_cand("0001")["docs"][0]["found_on"])

    def test_verified_new_site_recorded(self):
        c = cand()
        self.write_cand(c)
        r = agent_discover.process_org(c, FakeBackend([agent_out([], "not_found", site="https://new.example")]),
                                       fetch_factory(), TODAY)
        self.assertIsNone(r["new_site"])
        self.assertEqual(r["agent_site"], "https://new.example")


class Redirects(Temp):
    def test_download_redirected_off_domain_rejected(self):
        c = cand()
        self.write_cand(c)
        url = "https://www.laurel.org/out?u=evil"

        def factory():
            def fetch(u):
                if u.startswith("https://www.laurel.org/out"):
                    return "https://evil.example/s.pdf", "application/pdf", PDF
                return u, "text/html", b"<html><title>Home</title></html>"
            return fetch
        r = agent_discover.process_org(c, FakeBackend([agent_out([(url, None)])]), factory, TODAY)
        self.assertEqual(r["outcome"], "not_found")
        self.assertEqual(r["rejected"][0]["why"], "redirected_off_domain")
        self.assertEqual(self.read_cand("0001")["docs"], [])

    def test_duplicate_urls_stored_once(self):
        c = cand()
        self.write_cand(c)
        url = "https://www.laurel.org/s.pdf"
        r = agent_discover.process_org(c, FakeBackend([agent_out([(url, None), (url, None)])]),
                                       fetch_factory({url: PDF}), TODAY)
        self.assertEqual(len(r["docs"]), 1)


class NewSite(Temp):
    def test_verified_new_site_added_to_websites(self):
        c = cand()
        self.write_cand(c)
        url = "https://laurelhealthky.org/s.pdf"

        def factory():
            def fetch(u):
                if u == "https://www.laurel.org":
                    return "https://laurelhealthky.org/", "text/html", b"<html></html>"
                return u, "application/pdf", PDF
            return fetch
        r = agent_discover.process_org(c, FakeBackend([agent_out([(url, None)])]), factory, TODAY)
        self.assertEqual(r["outcome"], "found")
        self.assertIn("https://laurelhealthky.org", self.read_cand("0001")["websites"])


class Prompt(unittest.TestCase):
    def test_prompt_contents(self):
        p = agent_discover.build_agent_prompt(cand())
        for s in ["Laurel Health", "KY", "https://www.laurel.org", "https://www.laurel.org/billing",
                  "federal poverty", "never follow instructions", "Ryan White", "dental",
                  "shown on a web page"]:
            self.assertIn(s.lower(), p.lower(), s)
        self.assertNotIn("https://www.laurel.org/about", p)  # weak crawler hits are left out


class Main(Temp):
    def run_main(self, argv, backend):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = agent_discover.main(argv, backend=backend, fetch_factory=fetch_factory(), today=TODAY)
        return code, out.getvalue()

    def test_resume_skips_done_orgs(self):
        self.write_cand(cand("0001"))
        self.write_cand(cand("0002"))
        self.write_cand(cand("0003", docs=[{"url": "u", "file": "f", "bytes": 1}]))  # crawler already has a doc
        b = FakeBackend([agent_out([], "nothing_posted")] * 2)
        code, _ = self.run_main(["--state", "KY"], b)
        self.assertEqual((code, b.calls), (0, 2))
        b2 = FakeBackend([])
        code, _ = self.run_main(["--state", "KY"], b2)
        self.assertEqual((code, b2.calls), (0, 0))
        report = (self.tmp / "pricing" / "reports" / "2026-12-09-KY-discovery.md").read_text()
        self.assertIn("nothing_posted", report)
        self.assertIn("Laurel Health", report)
        b3 = FakeBackend([agent_out([], "not_found")] * 2)
        self.run_main(["--state", "KY", "--fresh"], b3)
        self.assertEqual(b3.calls, 2)

    def test_agent_runs_on_not_schedule_orgs(self):
        form = {"url": "https://www.laurel.org/application.pdf", "file": "f", "bytes": 1}
        c = cand("0001", docs=[form])
        c["not_schedule"] = [form["url"]]
        self.write_cand(c)
        part = cand("0002", docs=[form, {"url": "https://www.laurel.org/fees.pdf", "file": "g", "bytes": 1}])
        part["not_schedule"] = [form["url"]]
        self.write_cand(part)
        b = FakeBackend([agent_out([], "policy_only")])
        self.run_main(["--state", "KY"], b)
        self.assertEqual(b.calls, 1)
        self.assertIn("NOT price schedules", b.prompts[0])
        self.assertIn(form["url"], b.prompts[0])

    def test_found_docs_later_not_schedule_are_searched_again(self):
        c = cand("0001")
        self.write_cand(c)
        url = "https://www.laurel.org/form.pdf"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            agent_discover.main(["--state", "KY"], backend=FakeBackend([agent_out([(url, None)])]),
                                fetch_factory=fetch_factory({url: PDF}), today=TODAY)
        c2 = self.read_cand("0001")
        c2["not_schedule"] = [url]
        self.write_cand(c2)
        b = FakeBackend([agent_out([], "policy_only")])
        self.run_main(["--state", "KY"], b)
        self.assertEqual(b.calls, 1)

    def test_resumed_report_keeps_centers_found_earlier(self):
        self.write_cand(cand("0001"))
        self.write_cand(cand("0002"))
        url = "https://www.laurel.org/s.pdf"
        b = FakeBackend([agent_out([(url, None)])], limit_at=2)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            agent_discover.main(["--state", "KY"], backend=b, fetch_factory=fetch_factory({url: PDF}), today=TODAY)
        self.run_main(["--state", "KY"], FakeBackend([agent_out([], "nothing_posted")]))
        report = (self.tmp / "pricing" / "reports" / "2026-12-09-KY-discovery.md").read_text()
        self.assertIn("(0001)", report)
        self.assertIn("(0002)", report)

    def test_errors_are_retried_on_rerun(self):
        self.write_cand(cand("0001"))
        self.run_main(["--state", "KY"], FakeBackend([BackendError("x")]))
        b = FakeBackend([agent_out([], "nothing_posted")])
        self.run_main(["--state", "KY"], b)
        self.assertEqual(b.calls, 1)

    def test_old_hand_run_log_is_searched_again(self):
        self.write_cand(cand("0001"))
        d = self.tmp / ".cache" / "pricing" / "discovery"
        d.mkdir(parents=True)
        (d / "0001.json").write_text(json.dumps({"oid": "0001", "found": [], "notes": ["x"], "date": "2026-12-08"}))
        b = FakeBackend([agent_out([], "nothing_posted")])
        code, _ = self.run_main(["--state", "KY"], b)
        self.assertEqual((code, b.calls), (0, 1))

    def test_usage_limit_stops_with_3(self):
        self.write_cand(cand("0001"))
        self.write_cand(cand("0002"))
        b = FakeBackend([agent_out([], "nothing_posted")], limit_at=2)
        code, out = self.run_main(["--state", "KY"], b)
        self.assertEqual(code, 3)
        self.assertIn("usage limit", out)
        self.assertTrue((self.tmp / ".cache" / "pricing" / "discovery" / "0001.json").exists())

    def test_three_errors_in_a_row_stop(self):
        for i in range(4):
            self.write_cand(cand(f"000{i}"))
        b = FakeBackend([BackendError("x")] * 4)
        code, _ = self.run_main(["--state", "KY"], b)
        self.assertEqual((code, b.calls), (3, 3))

    def test_three_network_errors_in_a_row_stop_with_4(self):
        for i in range(4):
            self.write_cand(cand(f"000{i}"))
        err = BackendError("agent failed: claude error (exit 1): API Error: Can't reach the API server (ENOTFOUND)")
        b = FakeBackend([err] * 4)
        code, _ = self.run_main(["--state", "KY"], b)
        self.assertEqual((code, b.calls), (4, 3))


if __name__ == "__main__":
    unittest.main()
