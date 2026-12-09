import base64
import json
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
from pathlib import Path

from tests.pricing import _paths  # noqa: F401
import register

TINY_WEBP = base64.b64decode("UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA==")
PDF = b"%PDF-1.4\n" + b"x" * 400


def fetcher(pages: dict, redirects: dict | None = None):
    """Fake fetch: pages maps url -> bytes (or an exception to raise); redirects maps url -> final url."""
    redirects = redirects or {}

    def fetch(url):
        v = pages.get(url, b"<html><title>Home</title></html>")
        if isinstance(v, Exception):
            raise v
        return redirects.get(url, url), "text/html", v
    return fetch


class TempRoot(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._old = register.ROOT
        register.ROOT = self.tmp

    def tearDown(self):
        register.ROOT = self._old
        shutil.rmtree(self.tmp)


class Domains(unittest.TestCase):
    def test_host_strips_www_and_case(self):
        self.assertEqual(register.host("https://WWW.Example.org/a"), "example.org")

    def test_redirect_target_becomes_allowed(self):
        fetch = fetcher({}, {"https://www.cherokeehealth.com": "https://www.rvh.org/"})
        hosts, new = register.allowed_hosts({"websites": ["https://www.cherokeehealth.com"]}, fetch)
        self.assertIn("rvh.org", hosts)
        self.assertIn("cherokeehealth.com", hosts)
        self.assertEqual(new, "https://www.rvh.org")

    def test_userinfo_url_rejected(self):
        self.assertEqual(register.host("http://center.org:80@evil.com/a.pdf"), "evil.com")
        self.assertFalse(register.doc_allowed("http://center.org:80@evil.com/a.pdf", None, {"center.org"}, fetcher({})))
        self.assertFalse(register.doc_allowed("http://user@center.org/a.pdf", None, {"center.org"}, fetcher({})))

    def test_found_on_redirected_off_domain_does_not_vouch(self):
        cdn = "https://cdn.x/s.pdf"
        page = "https://a.org/go"
        f = fetcher({page: f'<a href="{cdn}">x</a>'.encode()}, {page: "https://evil.example/page"})
        self.assertFalse(register.doc_allowed(cdn, page, {"a.org"}, f))

    def test_redirect_to_site_builder_file_host_ok(self):
        url = "https://www.trinity.net/_files/ugd/x.pdf"
        self.assertTrue(register.landed_ok(url, "https://a99b.filesusr.com/ugd/x.pdf", {"trinity.net"}))
        self.assertFalse(register.landed_ok(url, "https://evil.example/x.pdf", {"trinity.net"}))
        self.assertTrue(register.landed_ok("https://s.org/s/fees.pdf", "https://static1.squarespace.com/x.pdf", {"s.org"}))

    def test_social_media_site_is_not_an_org_domain(self):
        hosts, _ = register.allowed_hosts({"websites": ["https://www.facebook.com", "https://m.facebook.com/x",
                                                        "https://a.org"]}, fetcher({}))
        self.assertEqual(hosts, {"a.org"})

    def test_blocked_website_still_listed(self):
        fetch = fetcher({"https://a.org": urllib.error.HTTPError("https://a.org", 403, "Forbidden", {}, None)})
        hosts, new = register.allowed_hosts({"websites": ["https://a.org"]}, fetch)
        self.assertEqual(hosts, {"a.org"})
        self.assertIsNone(new)

    def test_unredirected_new_site_not_allowed(self):
        hosts, new = register.allowed_hosts({"websites": ["https://a.org"]}, fetcher({}))
        self.assertIsNone(new)
        self.assertFalse(register.doc_allowed("https://evil.example/x.pdf", None, hosts, fetcher({})))

    def test_own_host_subdomain_and_hrsa_allowed(self):
        hosts = {"a.org"}
        f = fetcher({})
        self.assertTrue(register.doc_allowed("https://a.org/s.pdf", None, hosts, f))
        self.assertTrue(register.doc_allowed("https://files.a.org/s.pdf", None, hosts, f))
        self.assertTrue(register.doc_allowed("https://bphc.hrsa.gov/x.pdf", None, hosts, f))
        self.assertFalse(register.doc_allowed("https://nota.org/s.pdf", None, hosts, f))

    def test_cdn_file_allowed_when_linked_from_org_page(self):
        cdn = "https://cdn.files.example/u/Sliding%20Fee.pdf"
        page = "https://a.org/billing"
        linked = fetcher({page: b'<a href="https://cdn.files.example/u/Sliding Fee.pdf#page=1">Fees</a>'})
        self.assertTrue(register.doc_allowed(cdn, page, {"a.org"}, linked))
        unlinked = fetcher({page: b"<a href=\"https://elsewhere.example/other.pdf\">x</a>"})
        self.assertFalse(register.doc_allowed(cdn, page, {"a.org"}, unlinked))

    def test_file_host_used_by_org_page_allowed(self):
        page = "https://bshc.org/financial"
        body = b'<img src="https://irp.cdn-website.com/c1/dms3rep/multi/opt/FPL+Chart-640w.PNG">'
        f = fetcher({page: body})
        self.assertTrue(register.doc_allowed("https://irp.cdn-website.com/c1/dms3rep/multi/opt/FPL+Chart-1920w.PNG",
                                             page, {"bshc.org"}, f))
        self.assertFalse(register.doc_allowed("https://other-cdn.example/x.png", page, {"bshc.org"}, f))

    def test_link_after_a_hash_in_the_page_is_seen(self):
        page = "https://a.org/billing"
        body = b'<style>a{color:#fff}</style><a href="#top">top</a><a href="https://cdn.x/s.pdf">Fees</a>'
        self.assertTrue(register.doc_allowed("https://cdn.x/s.pdf", page, {"a.org"}, fetcher({page: body})))

    def test_found_on_must_itself_be_allowed(self):
        cdn = "https://cdn.files.example/s.pdf"
        page = "https://directory.example/clinic"
        f = fetcher({page: f'<a href="{cdn}">x</a>'.encode()})
        self.assertFalse(register.doc_allowed(cdn, page, {"a.org"}, f))

    def test_non_http_url_rejected(self):
        f = fetcher({})
        for u in ["file:///etc/passwd", "javascript:alert(1)", "ftp://a.org/x.pdf", "", None]:
            self.assertFalse(register.doc_allowed(u, None, {"a.org"}, f), u)
        self.assertFalse(register.doc_allowed("https://cdn.x/x.pdf", "file:///etc/passwd", {"a.org"}, f))


class Store(TempRoot):
    def test_pdf_stored_by_url_hash(self):
        p = register.store("0001", "https://a.org/s.pdf", PDF, "application/pdf")
        self.assertEqual(p.suffix, ".pdf")
        self.assertTrue(str(p).startswith(str(self.tmp / ".cache" / "pricing" / "docs" / "0001")))
        self.assertEqual(p.read_bytes(), PDF)

    def test_error_page_not_stored(self):
        page = b"<html><head><title>403 Forbidden</title></head><body>" + b"x" * 480 + b"</body></html>"
        self.assertIsNone(register.store("0001", "https://a.org/s.pdf", page, "text/html"))
        nf = b"<html><head><title>Page Not Found</title></head><body>" + b"x" * 480 + b"</body></html>"
        self.assertIsNone(register.store("0001", "https://a.org/s.pdf", nf, "text/html"))
        self.assertIsNone(register.store("0001", "https://a.org/s.pdf", b"%PDF-1.4" + b"x" * 92, "application/pdf"))

    def test_bot_check_page_not_stored(self):
        for t in [b"Just a moment...", b"Attention Required! | Cloudflare", b"Captcha check"]:
            page = b"<html><head><title>" + t + b"</title></head><body>" + b"x" * 480 + b"</body></html>"
            self.assertIsNone(register.store("0001", "https://a.org/s", page, "text/html"), t)

    def test_html_schedule_stored(self):
        page = b"<html><head><title>Sliding Fee Scale</title></head><body>" + b"<td>$20</td>" * 40 + b"</body></html>"
        self.assertEqual(register.store("0001", "https://a.org/fees", page, "text/html").suffix, ".html")

    @unittest.skipUnless(shutil.which("textutil"), "needs macOS textutil")
    def test_docx_converted_to_html(self):
        src = self.tmp / "in.txt"
        src.write_text("Sliding fee: $25 nominal fee " * 20)
        subprocess.run(["textutil", "-convert", "docx", str(src), "-output", str(self.tmp / "in.docx")], check=True)
        p = register.store("0001", "https://a.org/fees.docx", (self.tmp / "in.docx").read_bytes(), "application/octet-stream")
        self.assertEqual(p.suffix, ".html")
        self.assertIn("nominal fee", p.read_text(errors="replace"))

    def test_unknown_bytes_not_stored(self):
        self.assertIsNone(register.store("0001", "https://a.org/x.zip", b"PK\x03\x04" + b"x" * 400, "application/zip"))

    @unittest.skipUnless(shutil.which("sips"), "needs macOS sips")
    def test_webp_named_png_converted(self):
        p = register.store("0001", "https://a.org/fees.png", TINY_WEBP + b"\0" * 200, "image/png")
        self.assertIsNotNone(p)
        self.assertEqual(p.suffix, ".png")
        self.assertTrue(p.read_bytes().startswith(b"\x89PNG"))

    @unittest.skipUnless(shutil.which("textutil"), "needs macOS textutil")
    def test_doc_converted_to_html(self):
        src = self.tmp / "in.txt"
        src.write_text("Sliding fee: $20 at 100% " * 20)
        subprocess.run(["textutil", "-convert", "doc", str(src), "-output", str(self.tmp / "in.doc")], check=True)
        data = (self.tmp / "in.doc").read_bytes()
        self.assertTrue(data.startswith(bytes.fromhex("D0CF11E0A1B11AE1")))
        p = register.store("0001", "https://a.org/fees.doc", data, "application/msword")
        self.assertEqual(p.suffix, ".html")
        self.assertIn("Sliding fee", p.read_text(errors="replace"))


class Merge(TempRoot):
    def test_merge_replaces_same_url_keeps_others(self):
        d = self.tmp / ".cache" / "pricing" / "candidates"
        d.mkdir(parents=True)
        (d / "0001.json").write_text(json.dumps({
            "oid": "0001", "candidates": [{"url": "https://a.org/old.pdf", "score": 12, "via": "https://a.org/b"}],
            "docs": [{"url": "https://a.org/old.pdf", "file": "f1", "bytes": 1},
                     {"url": "https://a.org/new.pdf", "file": "stale", "bytes": 1}]}))
        register.merge_into_candidates("0001", [{"url": "https://a.org/new.pdf", "file": "f2", "bytes": 2,
                                                 "via": "agent", "found_on": "https://a.org/billing"}])
        c = json.loads((d / "0001.json").read_text())
        files = {x["url"]: x["file"] for x in c["docs"]}
        self.assertEqual(files, {"https://a.org/old.pdf": "f1", "https://a.org/new.pdf": "f2"})
        new = next(x for x in c["docs"] if x["url"] == "https://a.org/new.pdf")
        self.assertEqual(new["via"], "agent")
        self.assertEqual(new["found_on"], "https://a.org/billing")


if __name__ == "__main__":
    unittest.main()
