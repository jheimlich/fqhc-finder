"""Tests for scripts/build_pages.py: the static state, city and center pages and the sitemap."""
import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import build_pages as bp  # noqa: E402

BASE = "https://communityhealthfinder.org"
HOSTILE = '<script>alert("x")</script> & "Clinic"'

SITES = [
    {"id": "BPS-H80-001", "n": "Downtown Clinic", "o": "Music City Health", "oid": "040600",
     "a": "100 Main St", "c": "NASHVILLE", "s": "TN", "z": "37203", "p": "(615) 555-1234",
     "w": "https://example.org", "y": 36.16, "x": -86.78, "h": 40},
    {"id": "BPS-H80-002", "n": "East Clinic", "o": "Music City Health", "oid": "040600",
     "a": "200 East St", "c": "Nashville", "s": "TN", "z": "37206", "p": "", "w": "",
     "y": 36.17, "x": -86.75, "f": ["school"]},
    {"id": "BPS-H80-003", "n": HOSTILE, "o": HOSTILE, "oid": "09E<x>",
     "a": "1 <b>Rd</b>", "c": "Cañon City", "s": "CO", "z": "81212", "p": "719-555-0000",
     "w": "javascript:alert(1)", "y": 38.44, "x": -105.24},
]
PRICING = {"040600": {
    "tiers": [100, 125, 150, 200],
    "fees": [{"service": "medical", "primary": True, "type": "flat", "amounts": [25, 35, 50, 75], "unit": "per visit"},
             {"service": "dental", "primary": True, "type": "flat", "amounts": [40, None, None, None]}],
    "effective": "2026-01-01", "fpg_year": 2026, "source": "https://example.org/fees.pdf",
    "verified_on": "2026-02-01", "stale": False, "source_kind": "center_site"}}
CITIES = {"Nashville, TN": [36.16, -86.78]}


def ld_blocks(page):
    return [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]


def ld_types(page):
    out = []
    for block in ld_blocks(page):
        for node in block.get("@graph", [block]):
            out.append(node["@type"])
    return out


class Slug(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(bp.slugify("St. Louis"), "st-louis")
        self.assertEqual(bp.slugify("NASHVILLE"), "nashville")

    def test_accents_folded(self):
        self.assertEqual(bp.slugify("Cañon City"), "canon-city")
        self.assertEqual(bp.slugify("San Germán"), "san-german")

    def test_hostile_is_safe_ascii(self):
        for s in ["../../etc/passwd", "<script>", "a/b\\c", "  --x--  ", "日本", ""]:
            slug = bp.slugify(s)
            self.assertRegex(slug, r"^[a-z0-9]+(-[a-z0-9]+)*$", s)


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = dict(bp.render_pages(SITES, PRICING, CITIES, langs=("en", "es")))

    def page(self, path):
        self.assertIn(path, self.pages, sorted(self.pages)[:20])
        return self.pages[path]

    def common(self, html, canonical):
        self.assertRegex(html, r"<title>[^<]+</title>")
        self.assertRegex(html, r'<meta name="description" content="[^"]+">')
        self.assertIn(f'<link rel="canonical" href="{canonical}">', html)
        self.assertIn('<main id="main">', html)
        self.assertIn('<nav aria-label="Breadcrumb"', html)
        self.assertGreaterEqual(len(ld_blocks(html)), 1)
        self.assertIn("BreadcrumbList", ld_types(html))

    def test_paths_are_safe(self):
        for path in self.pages:
            self.assertRegex(path, r"^[a-z0-9/._-]+$")
            self.assertNotIn("..", path)

    def test_state_page(self):
        html = self.page("state/tn/index.html")
        self.common(html, f"{BASE}/state/tn/")
        self.assertIn("<h1>Community health centers in Tennessee</h1>", html)
        self.assertIn('href="/city/tn/nashville/"', html)
        self.assertIn("2 health center", html)
        self.assertIn("regardless of", html)
        self.assertIn('<a class="btn primary" href="/?lang=en">', html)  # link to the search, in English
        self.assertIn('data-i18n="emergency">In an emergency, call 911. For crisis support, call or text 988.</p>', html)
        self.assertIn('data-i18n="counting">We count searches by area', html)

    def test_state_index(self):
        html = self.page("state/index.html")
        self.common(html, f"{BASE}/state/")
        self.assertIn('href="/state/tn/"', html)
        self.assertIn('href="/state/co/"', html)

    def test_city_page(self):
        html = self.page("city/tn/nashville/index.html")
        self.common(html, f"{BASE}/city/tn/nashville/")
        self.assertIn("Nashville, TN", html)
        self.assertIn('href="tel:+16155551234"', html)
        self.assertIn('href="/?q=Nashville%2C%20TN&amp;lang=en"', html)
        self.assertIn('href="/state/tn/"', html)
        self.assertIn('href="/center/040600/"', html)
        self.assertIn("$25", html)  # sliding-fee summary
        self.assertIn("$75", html)
        self.assertIn("https://example.org/fees.pdf", html)
        clinics = [n for b in ld_blocks(html) for n in b.get("@graph", [b]) if n["@type"] == "MedicalClinic"]
        self.assertEqual(len(clinics), 2)
        c = clinics[0]
        self.assertEqual(c["telephone"], "+1-615-555-1234")
        self.assertEqual(c["address"]["@type"], "PostalAddress")
        self.assertEqual(c["address"]["postalCode"], "37203")
        self.assertEqual(c["geo"]["latitude"], 36.16)
        self.assertEqual(c["parentOrganization"]["@type"], "MedicalOrganization")
        self.assertNotIn("25", json.dumps(c.get("priceRange", "")))  # no prices in structured data

    def test_city_search_falls_back_to_zip(self):
        html = self.page("city/co/canon-city/index.html")
        self.assertIn('href="/?q=81212&amp;lang=en"', html)

    def test_center_page(self):
        html = self.page("center/040600/index.html")
        self.common(html, f"{BASE}/center/040600/")
        self.assertIn("<h1>Music City Health</h1>", html)
        self.assertIn("MedicalOrganization", ld_types(html))
        self.assertIn('href="tel:+16155551234"', html)
        self.assertIn("<table", html)  # fee table
        self.assertIn('href="/city/tn/nashville/"', html)

    def test_hostile_name_escaped(self):
        hostile_pages = [p for p, h in self.pages.items() if "co/" in p or "center/09e" in p]
        self.assertTrue(hostile_pages)
        for path in hostile_pages:
            html = self.pages[path]
            self.assertNotIn("<script>alert", html, path)
            self.assertNotIn("<b>Rd", html, path)
            self.assertNotIn('href="javascript:', html, path)
            # the only </script> sequences close our own JSON-LD blocks
            self.assertEqual(html.count("</script>"), html.count('<script type="application/ld+json">'), path)
            for block in ld_blocks(html):
                self.assertIsInstance(block, dict)
        self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; &quot;Clinic&quot;",
                      self.pages["city/co/canon-city/index.html"])

    def test_titles_and_descriptions_unique(self):
        titles = [re.search(r"<title>(.*?)</title>", h).group(1) for h in self.pages.values()]
        self.assertEqual(len(titles), len(set(titles)))
        descs = [re.search(r'<meta name="description" content="(.*?)">', h).group(1) for h in self.pages.values()]
        self.assertEqual(len(descs), len(set(descs)))

    def test_spanish_pages_and_hreflang(self):
        es = self.page("es/city/tn/nashville/index.html")
        self.assertIn('<html lang="es">', es)
        self.assertIn(f'<link rel="canonical" href="{BASE}/es/city/tn/nashville/">', es)
        self.assertIn(f'<link rel="alternate" hreflang="en" href="{BASE}/city/tn/nashville/">', es)
        self.assertIn(f'<link rel="alternate" hreflang="x-default" href="{BASE}/city/tn/nashville/">', es)
        self.assertIn("En una emergencia, llame al 911", es)
        self.assertIn("lang=es", es)
        en = self.page("city/tn/nashville/index.html")
        self.assertIn(f'<link rel="alternate" hreflang="es" href="{BASE}/es/city/tn/nashville/">', en)
        self.assertIn('href="/es/city/tn/nashville/"', en)  # language switch link

    def test_english_only(self):
        pages = dict(bp.render_pages(SITES, PRICING, CITIES, langs=("en",)))
        self.assertFalse([p for p in pages if p.startswith("es/")])
        self.assertNotIn('hreflang="es"', pages["city/tn/nashville/index.html"])


class Sitemap(unittest.TestCase):
    NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"

    def test_single_sitemap(self):
        urls = [f"{BASE}/", f"{BASE}/state/tn/", f"{BASE}/city/tn/a&b/"]
        files = dict(bp.sitemap_files(urls))
        self.assertEqual(list(files), ["sitemap.xml"])
        root = ET.fromstring(files["sitemap.xml"])
        self.assertEqual(root.tag, self.NS + "urlset")
        self.assertEqual([e.text for e in root.iter(self.NS + "loc")], urls)

    def test_index_when_too_many(self):
        urls = [f"{BASE}/p{i}/" for i in range(25)]
        files = dict(bp.sitemap_files(urls, max_urls=10))
        self.assertEqual(sorted(files), ["sitemap-1.xml", "sitemap-2.xml", "sitemap-3.xml", "sitemap.xml"])
        index = ET.fromstring(files["sitemap.xml"])
        self.assertEqual(index.tag, self.NS + "sitemapindex")
        self.assertEqual([e.text for e in index.iter(self.NS + "loc")],
                         [f"{BASE}/sitemap-{i}.xml" for i in (1, 2, 3)])
        got = [e.text for f in ("sitemap-1.xml", "sitemap-2.xml", "sitemap-3.xml")
               for e in ET.fromstring(files[f]).iter(self.NS + "loc")]
        self.assertEqual(got, urls)

    def test_all_page_urls_in_sitemap(self):
        pages = dict(bp.render_pages(SITES, PRICING, CITIES, langs=("en", "es")))
        urls = bp.page_urls(pages)
        self.assertIn(f"{BASE}/", urls)
        self.assertIn(f"{BASE}/es/city/tn/nashville/", urls)
        self.assertEqual(len(urls), len(pages) + 1)


class FileLimit(unittest.TestCase):
    def test_guard(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(5):
                (Path(d) / "sub").mkdir(exist_ok=True)
                (Path(d) / "sub" / f"{i}.html").write_text("x")
            self.assertEqual(bp.count_files(d), 5)
            bp.check_file_limit(d, limit=5)
            with self.assertRaises(SystemExit):
                bp.check_file_limit(d, limit=4)

    def test_spanish_dropped_when_it_would_not_fit(self):
        self.assertEqual(bp.choose_langs(existing=1000, pages_per_lang=500, limit=20000), ("en", "es"))
        self.assertEqual(bp.choose_langs(existing=1000, pages_per_lang=9800, limit=20000), ("en",))


# ---------------------------------------------------------------- review fixes

def site(**kw):
    base = {"id": "S", "n": "Clinic", "o": "Org", "oid": "1", "a": "1 Main St", "c": "Memphis", "s": "TN",
            "z": "38103", "p": "(901) 555-0100", "w": "", "y": 35.1, "x": -90.0}
    base.update(kw)
    return base


class PhoneExtensions(unittest.TestCase):
    def test_parse_phone(self):
        self.assertEqual(bp.parse_phone("215-985-4448 x54448"), ("2159854448", "54448"))
        self.assertEqual(bp.parse_phone("(615) 555-1234"), ("6155551234", ""))
        self.assertEqual(bp.parse_phone("215-985-4448 ext. 12"), ("2159854448", "12"))
        self.assertEqual(bp.parse_phone("12"), ("", ""))

    def test_extension_gets_call_button_and_text(self):
        s = site(n="Dental Clinic", c="Philadelphia", s="PA", p="215-985-4448 x54448")
        pages = dict(bp.render_pages([s], {}, {}, langs=("en",)))
        html = pages["city/pa/philadelphia/index.html"]
        self.assertIn('href="tel:+12159854448,54448"', html)
        self.assertIn("(215) 985-4448, ext. 54448", html)
        clinic = [n for b in ld_blocks(html) for n in b["@graph"] if n["@type"] == "MedicalClinic"][0]
        self.assertEqual(clinic["telephone"], "+1-215-985-4448 ext. 54448")

    def test_undialable_phone_text_still_shown(self):
        pages = dict(bp.render_pages([site(p="555-0100 (front desk)")], {}, {}, langs=("en",)))
        html = pages["city/tn/memphis/index.html"]
        self.assertIn("555-0100 (front desk)", html)
        self.assertNotIn('href="tel:', html)


class NullTiers(unittest.TestCase):
    SCHED = {"tiers": [100, 125, 150, 175, 200],
             "fees": [{"service": "medical", "primary": True, "type": "percent_discount",
                       "amounts": [None, 80, 60, 40, 20]},
                      {"service": "lab", "primary": True, "type": "percent_discount",
                       "amounts": [100, None, None, None, None]}],
             "effective": "2026-01-01", "fpg_year": 2026, "source": "https://e.org/f.pdf", "stale": False}

    def test_summary_names_the_tiers(self):
        html = bp.price_summary("en", self.SCHED)
        self.assertIn("Doctor visit: 80% off (up to 125%) to 20% off (up to 200%)", html)
        self.assertIn("Lab: 100% off (up to 100%)", html)
        self.assertNotIn("Lowest amounts", html)

    def test_table_never_says_not_offered(self):
        for lang, ask in (("en", "ask the center"), ("es", "pregunte al centro")):
            html = bp.fee_table(lang, self.SCHED)
            self.assertNotIn("not offered", html)
            self.assertNotIn("no se ofrece", html)
            self.assertIn(ask, html)

    def test_app_js_agrees(self):
        src = (ROOT / "public" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("not offered", src)
        self.assertNotIn("no se ofrece", src)
        self.assertIn('na: "ask the center"', src)
        self.assertIn('na: "pregunte al centro"', src)


class MixedTypes(unittest.TestCase):
    """A row with a flat nominal fee at the lowest level and percent discounts at the others."""
    SCHED = {"tiers": [100, 125, 150, 175, 200],
             "fees": [{"service": "medical", "primary": True, "type": "percent_discount",
                       "types": ["flat", "percent_discount", "percent_discount", "percent_discount", "percent_discount"],
                       "amounts": [25, 80, 60, 40, 20]},
                      {"service": "dental", "primary": True, "type": "percent_discount",
                       "types": ["flat", "percent_discount", "percent_discount", "percent_discount", "percent_discount"],
                       "amounts": [50, None, 60, 40, None]}],
             "effective": "2026-01-01", "fpg_year": 2026, "source": "https://e.org/f.pdf", "stale": False}

    def test_summary_keeps_dollars_and_percents_apart(self):
        html = bp.price_summary("en", self.SCHED)
        self.assertIn("Doctor visit: $25 (up to 100%), then 80% off (up to 125%) to 20% off (up to 200%)", html)
        self.assertIn("Dental: $50 (up to 100%), then 60% off (up to 150%) to 40% off (up to 175%)", html)
        self.assertNotIn("$25 (up to 100%) to", html)

    def test_summary_spanish(self):
        html = bp.price_summary("es", self.SCHED)
        self.assertIn("Consulta médica: $25 (hasta 100%), luego 80% de descuento (hasta 125%) a "
                      "20% de descuento (hasta 200%)", html)

    def test_single_type_summary_unchanged(self):
        html = bp.price_summary("en", {**self.SCHED, "fees": PRICING["040600"]["fees"], "tiers": PRICING["040600"]["tiers"]})
        self.assertIn("Doctor visit: $25 (up to 100%) to $75 (up to 200%) per visit", html)

    def test_table_formats_each_cell(self):
        html = bp.fee_table("en", self.SCHED)
        row = re.search(r"Doctor visit</th>(.*?)</tr>", html).group(1)
        self.assertEqual(re.findall(r"<td>(.*?)</td>", row),
                         ["$25", "80% off", "60% off", "40% off", "20% off", "full charge"])
        self.assertNotIn("25% off", html)


class BadRecord(unittest.TestCase):
    def test_bad_page_is_skipped(self):
        bad = site(id="B", n="Broken", oid="2", c="Nashville", z="37203")
        del bad["a"]  # rendering this site raises KeyError
        good = [site(id=f"G{i}", oid="1", c=f"Town{i}") for i in range(3)]
        pages = dict(bp.render_pages(good + [bad], {}, {}, langs=("en",), max_fail=0.5))
        self.assertNotIn("city/tn/nashville/index.html", pages)
        self.assertNotIn("center/2/index.html", pages)
        self.assertIn("city/tn/town0/index.html", pages)
        self.assertIn("state/tn/index.html", pages)

    def test_too_many_failures_abort(self):
        bad = site()
        del bad["a"]
        with self.assertRaises(SystemExit):
            dict(bp.render_pages([bad], {}, {}, langs=("en",)))


class Deterministic(unittest.TestCase):
    def test_same_name_orgs_sorted_by_oid_and_show_city(self):
        sites = [site(oid="9", o="Same Health", n="A", c="Memphis"),
                 site(oid="3", o="Same Health", n="B", c="Knoxville", z="37902")]
        html = dict(bp.render_pages(sites, {}, {}, langs=("en",)))["state/tn/index.html"]
        a = html.index('href="/center/3/">Same Health (Knoxville)</a>')
        b = html.index('href="/center/9/">Same Health (Memphis)</a>')
        self.assertLess(a, b)


class Fixes2Static(unittest.TestCase):
    def test_fee_caption_sits_outside_the_scroll_box(self):
        html = bp.fee_table("en", PRICING["040600"])
        self.assertNotIn("<caption>", html)
        cap = html.index('<p class="table-caption fine" id="fees-cap">')
        self.assertLess(cap, html.index('<div class="table-wrap">'))
        self.assertIn('<table class="fees" aria-describedby="fees-cap">', html)
        self.assertIn("Cost by household income", html[cap:html.index('<div class="table-wrap">')])

    def test_table_wrap_hugs_the_table(self):
        css = (ROOT / "public" / "styles.css").read_text()
        wrap = re.search(r"\.table-wrap \{[^}]*\}", css).group(0)
        self.assertIn("width: fit-content", wrap)
        self.assertIn("max-width: 100%", wrap)


class CostPlus(unittest.TestCase):
    def render(self, services=None, langs=("en", "es")):
        return dict(bp.render_pages(SITES, PRICING, CITIES, langs=langs, services=services))

    def test_center_page_links_cost_plus(self):
        pages = self.render()
        en, es = pages["center/040600/index.html"], pages["es/center/040600/index.html"]
        link = '<a href="https://costplusdrugs.com/" target="_blank" rel="noopener">'
        self.assertIn(f"Need prescriptions? {link}Compare cash prices at Mark Cuban Cost Plus Drugs</a> (not affiliated)", en)
        self.assertIn(f"¿Necesita medicamentos? {link}Compare precios en efectivo en Mark Cuban Cost Plus Drugs</a> (sin afiliación; sitio en inglés)", es)
        self.assertNotIn("on-site pharmacy; ask them", en)
        # After the fee section, before the locations.
        self.assertLess(en.index('id="fees"'), en.index("costplusdrugs.com"))
        self.assertLess(en.index("costplusdrugs.com"), en.index('id="locs"'))

    def test_pharmacy_orgs_are_told_to_ask_the_center_first(self):
        pages = self.render({"year": 2025, "orgs": {"040600": ["medical", "pharmacy"]}})
        self.assertIn("This center reports an on-site pharmacy; ask them about low-cost prescriptions first. Need prescriptions?",
                      pages["center/040600/index.html"])
        self.assertIn("Este centro informa que tiene farmacia propia; pregunte primero por medicamentos de bajo costo. ¿Necesita medicamentos?",
                      pages["es/center/040600/index.html"])

    def test_only_on_center_pages(self):
        for path, html in self.render(langs=("en",)).items():
            if not path.startswith("center/"):
                self.assertNotIn("costplusdrugs", html, path)


if __name__ == "__main__":
    unittest.main()


class Services(unittest.TestCase):
    SVC = {"year": 2025, "orgs": {"040600": ["dental", "medical"], "09E<x>": None}}

    def render(self, services, langs=("en", "es")):
        return dict(bp.render_pages(SITES, {}, CITIES, langs=langs, services=services))

    def test_services_listed_on_center_page(self):
        pages = self.render(self.SVC)
        en, es = pages["center/040600/index.html"], pages["es/center/040600/index.html"]
        self.assertIn("Services: Medical · Dental", en)
        self.assertIn("call to ask which locations", en)
        self.assertIn("2025 report to HRSA", en)
        self.assertIn("Servicios: Atención médica · Dental", es)
        self.assertIn("2025 del centro a HRSA", es)

    def test_service_names_are_unambiguous(self):
        pages = self.render({"year": 2025, "orgs": {"040600": ["substance_use", "pharmacy"]}})
        self.assertIn("Substance use treatment · On-site pharmacy", pages["center/040600/index.html"])
        self.assertIn("Tratamiento por uso de sustancias · Farmacia en el centro", pages["es/center/040600/index.html"])

    def test_services_not_reported(self):
        unknown = "Services: not reported — call to ask"
        for svc in ({"year": 2025, "orgs": {"040600": None}}, {"year": 2025, "orgs": {"040600": []}},
                    {"year": 2025, "orgs": {}}, None):
            html = self.render(svc, langs=("en",))["center/040600/index.html"]
            self.assertIn(unknown, html, svc)
            self.assertNotIn("Services: Medical", html)
        es = self.render({"year": 2025, "orgs": {}})["es/center/040600/index.html"]
        self.assertIn("Servicios: no informados — llame para preguntar", es)

    def test_services_on_city_cards_once_per_card_not_on_center_cards(self):
        pages = self.render(self.SVC, langs=("en",))
        city = pages["city/tn/nashville/index.html"]
        self.assertEqual(city.count('class="services"'), 2)  # two Nashville locations
        center = pages["center/040600/index.html"]
        self.assertEqual(center.count('class="services"'), 1)  # once, in the page head


class LoadServices(unittest.TestCase):
    def test_load_services_filters_and_tolerates_missing(self):
        import build_data
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(build_data, "ROOT", Path(d)):
                self.assertEqual(build_data.load_services({"A"}), {"year": None, "orgs": {}})
                (Path(d) / "services").mkdir()
                (Path(d) / "services" / "uds.json").write_text(json.dumps(
                    {"year": 2025, "source": ["x"], "orgs": {"A": ["dental"], "B": None}}))
                self.assertEqual(build_data.load_services({"A", "C"}), {"year": 2025, "orgs": {"A": ["dental"]}})


class Redirects(unittest.TestCase):
    def test_es_root_redirects_to_spanish_search(self):
        lines = [ln.split() for ln in (ROOT / "public" / "_redirects").read_text().splitlines()
                 if ln.strip() and not ln.startswith("#")]
        self.assertIn(["/es/", "/?lang=es", "302"], lines)
        self.assertIn(["/es", "/?lang=es", "302"], lines)

    def test_redirects_file_survives_a_build(self):
        with tempfile.TemporaryDirectory() as d:
            public = Path(d)
            (public / "_redirects").write_text("/es/ /?lang=es 302\n")
            (public / "es").mkdir()
            bp.build(public, SITES, PRICING, CITIES)
            self.assertEqual((public / "_redirects").read_text(), "/es/ /?lang=es 302\n")
            self.assertTrue((public / "es" / "state" / "index.html").exists())
        cf = (ROOT / "scripts" / "cf_build.sh").read_text()
        self.assertNotIn("_redirects", cf)
        self.assertNotRegex(cf, r"\brm\b")


class NoSchedule(unittest.TestCase):
    EN = "We don't have this center's fee schedule yet. Ask about the “sliding fee scale.”"
    ES = "Aún no tenemos la escala de tarifas de este centro. Pregunte por la “escala de tarifas móvil.”"

    def test_center_without_schedule_says_so(self):
        site = dict(SITES[0], oid="X1", o="Other Health", n="Other Clinic")
        pages = dict(bp.render_pages([SITES[0], site], PRICING, CITIES, langs=("en", "es")))
        import html as h
        self.assertIn(h.escape(self.EN), pages["center/x1/index.html"])
        self.assertIn(h.escape(self.ES), pages["es/center/x1/index.html"])
        self.assertNotIn(h.escape(self.EN), pages["center/040600/index.html"])  # has a fee table

    def test_same_words_as_the_search_cards(self):
        app = (ROOT / "public" / "app.js").read_text(encoding="utf-8")
        self.assertIn(f'noSchedule: "{self.EN}"', app)
        self.assertIn(f'noSchedule: "{self.ES}"', app)


class CenterSearchButton(unittest.TestCase):
    def test_multi_city_org_prefills_its_most_common_city(self):
        memphis = dict(SITES[0], id="M1", a="9 Beale St", c="Memphis", z="38103", y=35.14, x=-90.05)
        pages = dict(bp.render_pages([SITES[0], SITES[1], memphis], PRICING,
                                     {**CITIES, "Memphis, TN": [35.14, -90.05]}, langs=("en", "es")))
        self.assertIn('<a class="btn primary" href="/?q=Nashville%2C%20TN&amp;lang=en">',
                      pages["center/040600/index.html"])
        self.assertIn('<a class="btn primary" href="/?q=Nashville%2C%20TN&amp;lang=es">',
                      pages["es/center/040600/index.html"])

    def test_tie_is_broken_by_city_name(self):
        memphis = dict(SITES[0], id="M1", c="Memphis", z="38103")
        pages = dict(bp.render_pages([SITES[0], memphis], PRICING, {**CITIES, "Memphis, TN": [35.1, -90.0]},
                                     langs=("en",)))
        self.assertIn('href="/?q=Memphis%2C%20TN&amp;lang=en"', pages["center/040600/index.html"])


class SearchLinks(unittest.TestCase):
    def test_search_links_name_the_page_language(self):
        self.assertEqual(bp.search_href("en"), "/?lang=en")
        self.assertEqual(bp.search_href("es"), "/?lang=es")
        self.assertEqual(bp.search_href("en", "Nashville, TN"), "/?q=Nashville%2C%20TN&lang=en")
        self.assertEqual(bp.search_href("es", "37203"), "/?q=37203&lang=es")

    def test_english_pages_never_link_to_a_bare_search(self):
        pages = dict(bp.render_pages(SITES, PRICING, CITIES, langs=("en", "es")))
        for path, html in pages.items():
            if not path.startswith("es/"):
                self.assertNotIn('href="/"', html, path)
                for h in re.findall(r'href="(/\?[^"]*)"', html):
                    self.assertIn("lang=en", h, path)


class BlankCity(unittest.TestCase):
    def test_address_without_city_has_no_empty_part(self):
        site = {"id": "B1", "n": "Island Clinic", "o": "Island Health", "oid": "FM0001", "a": "1 Main St",
                "c": "", "s": "FM", "z": "96941", "p": "", "w": "", "y": 6.9, "x": 158.2}
        pages = dict(bp.render_pages([site], {}, {}, langs=("en",)))
        html = pages["center/fm0001/index.html"]
        self.assertIn("1 Main St, FM 96941", html)
        self.assertNotIn(", ,", html)
        self.assertNotIn("%2C%20%2C", html)
        self.assertEqual(bp.addr_text({"a": "1 Main St", "c": "kolonia", "s": "FM", "z": ""}), "1 Main St, Kolonia, FM")


class DentalOnlySites(unittest.TestCase):
    """A dental clinic whose org schedule has no dental row must not look like it only charges doctor visits."""
    NO_DENTAL = {"tiers": [100, 200],
                 "fees": [{"service": "medical", "primary": True, "type": "flat", "amounts": [35, 55]},
                          {"service": "behavioral", "primary": True, "type": "flat", "amounts": [5, 25]}],
                 "fpg_year": 2025, "source": "https://example.org/f.pdf", "stale": False}

    def test_dental_only_names(self):
        for n in ("Northside Dental Clinic", "SCHC Dental Clinic", "BSHC Mobile Dental Unit #1", "HomePlace Dental",
                  "Smith Dentistry"):
            self.assertTrue(bp.dental_only(n), n)
        for n in ("Downtown Clinic", "Medical and Dental Center", "Dentonville Clinic", ""):
            self.assertFalse(bp.dental_only(n), n)

    def test_card_says_ask_about_dental_first_when_schedule_has_none(self):
        html = bp.price_summary("en", self.NO_DENTAL, site_name="Northside Dental Clinic")
        lis = re.findall(r"<li>(.*?)</li>", html)
        self.assertEqual(lis[0], "Dental: ask the center")
        self.assertTrue(lis[1].startswith("Doctor visit"))  # medical prices stay
        es = bp.price_summary("es", self.NO_DENTAL, site_name="Northside Dental Clinic")
        self.assertEqual(re.findall(r"<li>(.*?)</li>", es)[0], "Dental: pregunte al centro")

    def test_card_puts_dental_row_first_when_there_is_one(self):
        lis = re.findall(r"<li>(.*?)</li>", bp.price_summary("en", PRICING["040600"], site_name="Smile Dental"))
        self.assertTrue(lis[0].startswith("Dental:"), lis)
        self.assertEqual(len(lis), 2)

    def test_other_sites_unchanged(self):
        html = bp.price_summary("en", self.NO_DENTAL, site_name="Downtown Clinic")
        self.assertNotIn("Dental", html)
        self.assertEqual(html, bp.price_summary("en", self.NO_DENTAL))

    def test_center_page_table_has_dental_row_for_dental_site(self):
        sites = [dict(SITES[0], oid="D1", o="Dent Org"), dict(SITES[0], id="D2", oid="D1", o="Dent Org",
                                                             n="Northside Dental Clinic")]
        pages = dict(bp.render_pages(sites, {"D1": self.NO_DENTAL}, CITIES, langs=("en", "es")))
        en, es = pages["center/d1/index.html"], pages["es/center/d1/index.html"]
        self.assertRegex(en, r'<tr><th scope="row">Dental</th><td colspan="3">ask the center</td></tr>')
        self.assertRegex(es, r'<tr><th scope="row">Dental</th><td colspan="3">pregunte al centro</td></tr>')
        plain = dict(bp.render_pages([dict(SITES[0], oid="D1", o="Dent Org")], {"D1": self.NO_DENTAL}, CITIES,
                                     langs=("en",)))
        self.assertNotIn(">Dental<", plain["center/d1/index.html"])


class PolishStatic(unittest.TestCase):
    STALE = {**PRICING["040600"], "stale": True, "fpg_year": 2025}

    def test_fee_table_note_starts_with_where_it_came_from(self):
        fine = re.search(r'<p class="fine">(.*?)</p>', bp.fee_table("en", self.STALE)).group(1)
        self.assertTrue(fine.startswith("From the center’s 2025 sliding fee schedule (may be out of date) · "), fine)
        fine_es = re.search(r'<p class="fine">(.*?)</p>', bp.fee_table("es", self.STALE)).group(1)
        self.assertTrue(fine_es.startswith("Según la escala de tarifas 2025 del centro (puede estar desactualizada) · "),
                        fine_es)

    def test_summary_note_has_no_bare_parenthesis(self):
        html = bp.price_summary("en", self.STALE)
        self.assertIn("From the center’s 2025 sliding fee schedule (may be out of date) · ", html)
        self.assertNotRegex(html, r"\. \(may be out of date\)")

    def test_card_buttons_come_before_the_price_block(self):
        pages = dict(bp.render_pages(SITES, PRICING, CITIES, langs=("en",)))
        page = pages["tn/nashville/index.html"] if "tn/nashville/index.html" in pages else next(
            v for k, v in pages.items() if 'class="price known"' in v)
        li = page[page.index('<li class="card">'):]
        li = li[:li.index("</li>\n") if "</li>\n" in li else len(li)]
        self.assertLess(li.index('class="actions"'), li.index('class="price'))


class AboveCutoff(unittest.TestCase):
    """Walkthrough (Boston, 250% FPG): "full charge" with no reassurance scared him off the centers that have prices."""
    SCHED = NullTiers.SCHED

    def test_fee_table_says_you_cant_be_turned_away_above_the_last_level(self):
        for lang, want in (("en", "can't be turned away"), ("es", "no lo pueden rechazar")):
            html = __import__("html").unescape(bp.fee_table(lang, self.SCHED))
            self.assertIn(want, html)
            self.assertIn("self-pay" if lang == "en" else "sin seguro", html)

    def test_city_summary_says_it_too(self):
        self.assertIn("can't be turned away", __import__("html").unescape(bp.price_summary("en", self.SCHED)))

    def test_zero_percent_off_reads_full_charge(self):
        self.assertEqual(bp.fmt_fee("en", "percent_discount", 0), "full charge")
        self.assertEqual(bp.fmt_fee("es", "percent_discount", 0), "tarifa completa")


class LimitedSites(unittest.TestCase):
    """Walkthrough: a 4 hr/week domestic-violence shelter clinic showed a plain "At a shelter" badge."""

    def page(self, lang, **kw):
        pages = dict(bp.render_pages([site(**kw)], {}, {}, langs=(lang,)))
        key = "city/tn/memphis/index.html" if lang == "en" else "es/city/tn/memphis/index.html"
        return __import__("html").unescape(pages[key])

    def test_shelter_badge_warns_residents_only(self):
        self.assertIn('<li class="warn">At a shelter — usually for residents only</li>', self.page("en", f=["shelter"]))
        self.assertIn('<li class="warn">En un refugio — normalmente solo para residentes</li>', self.page("es", f=["shelter"]))

    def test_few_hours_badge_says_call_first(self):
        self.assertIn('<li class="warn">Open only 4 hrs/week — call first</li>', self.page("en", h=4))
        self.assertIn('<li class="warn">Abierto solo 4 h/semana — llame antes</li>', self.page("es", h=4))

    def test_full_hours_badge_stays_plain(self):
        self.assertIn("<li>40 hrs/week</li>", self.page("en", h=40))


class SpanishMedicineLink(unittest.TestCase):
    """Walkthrough (Spanish): the Cost Plus Drugs link opens an English-only site and didn't say so."""

    def test_spanish_note_says_the_site_is_in_english(self):
        self.assertIn("sitio en inglés", __import__("html").unescape(bp.rx_note("es", {}, "1")))

    def test_english_note_is_unchanged(self):
        self.assertNotIn("inglés", bp.rx_note("en", {}, "1"))


class ReportForms(unittest.TestCase):
    """Center pages: 'Report a wrong price' and 'Is this your center? Send us your schedule' (functions/api/report.js)."""

    def pages(self, pricing=PRICING):
        return dict(bp.render_pages(SITES, pricing, CITIES, langs=("en", "es")))

    def test_center_page_has_both_forms_posting_to_the_report_api(self):
        html = __import__("html").unescape(self.pages()["center/040600/index.html"])
        self.assertIn('id="report"', html)
        self.assertEqual(html.count('action="/api/report" method="post"'), 2)
        self.assertIn('name="oid" value="040600"', html)
        self.assertIn("See a wrong price or detail? Tell us", html)
        self.assertIn("Is this your center? Send us your sliding-fee schedule", html)
        for kind in ("price", "info", "closed", "other"):
            self.assertIn(f'<option value="{kind}"', html)
        self.assertIn('name="kind" value="schedule"', html)
        self.assertIn('type="email" name="email"', html)
        self.assertIn('name="website"', html, "honeypot")
        self.assertIn("Don't include health information", html)

    def test_spanish_forms(self):
        html = __import__("html").unescape(self.pages()["es/center/040600/index.html"])
        self.assertIn('name="lang" value="es"', html)
        self.assertIn("¿Ve un precio o dato equivocado? Avísenos", html)
        self.assertIn("¿Trabaja en este centro? Envíenos su escala de tarifas móvil", html)

    def test_unpriced_center_puts_the_schedule_form_first_and_open(self):
        html = self.pages(pricing={})["center/040600/index.html"]
        sched, wrong = html.index("Send us your sliding-fee schedule"), html.index("Tell us</summary>")
        self.assertLess(sched, wrong)
        self.assertIn('<details class="report" open>', html)

    def test_priced_center_keeps_both_closed(self):
        self.assertNotIn('<details class="report" open>', self.pages()["center/040600/index.html"])
