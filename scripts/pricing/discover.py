#!/usr/bin/env python3
"""
Find each health center organization's sliding-fee documents on its own website.

  python3 scripts/pricing/discover.py --state TN          # one state (pilot)
  python3 scripts/pricing/discover.py --oid 044110         # one organization
  python3 scripts/pricing/discover.py --all                # everyone (~1,500 orgs; takes a while)

Needs .cache/sites.csv (run scripts/build_data.py first).
Writes .cache/pricing/candidates/<oid>.json and downloads the best-scoring PDFs to .cache/pricing/docs/<oid>/.
Prints a summary and writes .cache/pricing/discover_<scope>.csv.

Polite by design: honors robots.txt, one request at a time per site with a delay, small page budget per org,
identifies itself with a descriptive User-Agent. Standard library only.
"""
import argparse
import csv
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".cache" / "pricing"
UA = "fqhc-finder-pricing-bot/0.1 (+https://communityhealthfinder.org; nonprofit patient-information project)"
DELAY = 1.0          # seconds between requests to the same site
PAGE_BUDGET = 8      # HTML pages fetched per org
PDF_BUDGET = 3       # PDFs downloaded per org
MAX_PDF = 15 * 1024 * 1024

def _ssl_context():
    """python.org builds on macOS ship without CA certs; fall back to the macOS keychains (still verifying)."""
    import os
    import ssl
    import subprocess
    ctx = ssl.create_default_context()
    if sys.platform == "darwin" and not os.environ.get("SSL_CERT_FILE") and not ctx.get_ca_certs():
        pem = ROOT / ".cache" / "macos-ca.pem"
        if not pem.exists():
            pem.parent.mkdir(parents=True, exist_ok=True)
            out = b""
            for kc in ("/System/Library/Keychains/SystemRootCertificates.keychain", "/Library/Keychains/System.keychain"):
                out += subprocess.run(["/usr/bin/security", "find-certificate", "-a", "-p", kc],
                                      capture_output=True, check=False).stdout
            pem.write_bytes(out)
        ctx.load_verify_locations(cafile=str(pem))
    return ctx


SSL_CTX = _ssl_context()

STRONG = re.compile(r"sliding|slide[-_ ]?fee|fee[-_ ]?scale|discount[-_ ]?(fee|program|schedule)|escala|tarifa", re.I)
MEDIUM = re.compile(r"financial[-_ ]?(assistance|aid|help)|patient[-_ ]?(fees|financial|billing)|uninsured|"
                    r"self[-_ ]?pay|afford|payment|billing|insurance|pricing|cost|fees", re.I)
NEGATIVE = re.compile(r"job|career|employ|board|minutes|audit|990|annual[-_ ]?report|newsletter|"
                      r"privacy|hipaa|rfp|bid|covid|vaccine|menu", re.I)


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self._href, self._text, self.body = [], None, [], []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)
        self.body.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


def score(url: str, text: str) -> int:
    s = f"{url} {text}"
    if NEGATIVE.search(urllib.parse.urlparse(url).path) and not STRONG.search(s):
        return 0
    pts = 0
    if STRONG.search(s):
        pts += 10
    if MEDIUM.search(s):
        pts += 3
    if url.lower().split("?")[0].endswith(".pdf"):
        pts += 2 if pts else 0
    return pts


class Site:
    """Fetches pages from one host, politely."""

    def __init__(self, base: str):
        self.base = base
        self.host = urllib.parse.urlparse(base).netloc.lower().removeprefix("www.")
        self.robots = urllib.robotparser.RobotFileParser()
        self.last = 0.0
        try:
            self.robots.set_url(urllib.parse.urljoin(base, "/robots.txt"))
            self._get_raw(urllib.parse.urljoin(base, "/robots.txt"), robots_check=False, parse_into=self.robots)
        except Exception:
            self.robots.parse([])  # unreachable robots.txt => allowed

    def same_site(self, url: str) -> bool:
        return urllib.parse.urlparse(url).netloc.lower().removeprefix("www.") == self.host

    def _get_raw(self, url, robots_check=True, parse_into=None, max_bytes=3_000_000):
        if robots_check and not self.robots.can_fetch(UA, url):
            raise PermissionError("disallowed by robots.txt")
        wait = DELAY - (time.monotonic() - self.last)
        if wait > 0:
            time.sleep(wait)
        self.last = time.monotonic()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/pdf,*/*;q=0.5"})
        with urllib.request.urlopen(req, timeout=20, context=SSL_CTX) as r:
            ctype = r.headers.get("Content-Type", "")
            data = r.read(max_bytes + 1)
            final = r.geturl()
        if parse_into is not None:
            parse_into.parse(data.decode("utf-8", "replace").splitlines())
        return final, ctype, data

    def get(self, url, max_bytes=3_000_000):
        return self._get_raw(url, max_bytes=max_bytes)


def load_orgs():
    path = ROOT / ".cache" / "sites.csv"
    if not path.exists():
        sys.exit("Missing .cache/sites.csv; run: python3 scripts/build_data.py")
    orgs = {}
    sites = defaultdict(Counter)
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            oid = r["BHCMIS Organization Identification Number"]
            orgs.setdefault(oid, {"oid": oid, "organization": r["Health Center Name"].strip(),
                                  "state": r["Health Center Organization State"].strip()})
            w = (r["Site Web Address"] or "").strip()
            if w and w.lower() not in {"n/a", "na", "none"}:
                if not w.lower().startswith("http"):
                    w = "https://" + w
                p = urllib.parse.urlparse(w)
                sites[oid][f"{p.scheme}://{p.netloc.lower()}"] += 1
    for oid, o in orgs.items():
        o["websites"] = [u for u, _ in sites[oid].most_common(2)]
    return orgs


def discover(org: dict) -> dict:
    result = {"oid": org["oid"], "organization": org["organization"], "state": org["state"],
              "websites": org["websites"], "checked": date.today().isoformat(),
              "candidates": [], "docs": [], "errors": []}
    if not org["websites"]:
        result["errors"].append("no website in HRSA data")
        return result

    found = {}   # url -> {score, text, kind, via}

    def add(url, text, via):
        url = url.split("#")[0]
        sc = score(url, text)
        if sc <= 0:
            return
        kind = "pdf" if url.lower().split("?")[0].endswith(".pdf") else "page"
        prev = found.get(url)
        if not prev or prev["score"] < sc:
            found[url] = {"url": url, "score": sc, "text": text[:120], "kind": kind, "via": via}

    for base in org["websites"]:
        try:
            site = Site(base)
        except Exception as e:  # noqa: BLE001
            result["errors"].append(f"{base}: {e}")
            continue
        fetched = 0
        queue = [(base, "home")]
        # Sitemaps often list pages that menus build with JavaScript.
        for sm in ("/sitemap.xml", "/sitemap_index.xml", "/page-sitemap.xml"):
            queue.append((urllib.parse.urljoin(base, sm), "sitemap"))
        seen = set()
        while queue and fetched < PAGE_BUDGET:
            url, via = queue.pop(0)
            if url in seen:
                continue
            seen.add(url)
            try:
                final, ctype, data = site.get(url)
                fetched += 1
            except Exception as e:  # noqa: BLE001
                if via == "home":
                    result["errors"].append(f"{url}: {type(e).__name__}: {str(e)[:100]}")
                continue
            text = data.decode("utf-8", "replace")
            if via == "sitemap" or "xml" in ctype:
                for loc in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text):
                    if loc.endswith(".xml") and len(queue) < 30:
                        queue.append((loc, "sitemap"))
                    elif site.same_site(loc):
                        add(loc, "", "sitemap")
                continue
            if "html" not in ctype:
                continue
            p = LinkParser()
            try:
                p.feed(text)
            except Exception:  # noqa: BLE001
                continue
            body = " ".join(" ".join(p.body).split())
            if via != "home" and STRONG.search(body):
                add(final, "page mentions sliding fee", via)
            for href, label in p.links:
                absu = urllib.parse.urljoin(final, href)
                if not absu.startswith("http"):
                    continue
                pdf = absu.lower().split("?")[0].endswith(".pdf")
                if not site.same_site(absu) and not pdf:
                    continue
                add(absu, label, url)
            # Follow the most promising same-site pages next.
            nxt = sorted((c for c in found.values() if c["kind"] == "page" and c["url"] not in seen and site.same_site(c["url"])),
                         key=lambda c: -c["score"])
            for c in nxt[:3]:
                queue.insert(0, (c["url"], "link"))

    cands = sorted(found.values(), key=lambda c: (-c["score"], c["kind"] != "pdf"))
    result["candidates"] = cands[:25]

    # Download the top PDFs so a reviewer (or extractor) can read them offline.
    outdir = CACHE / "docs" / org["oid"]
    sites_by_origin = {}
    for c in [c for c in cands if c["kind"] == "pdf" and c["score"] >= 10][:PDF_BUDGET]:
        try:
            p = urllib.parse.urlparse(c["url"])
            origin = f"{p.scheme}://{p.netloc}"
            site = sites_by_origin.get(origin) or sites_by_origin.setdefault(origin, Site(origin))
            _, ctype, data = site.get(c["url"], max_bytes=MAX_PDF)
            if not data.startswith(b"%PDF") or len(data) > MAX_PDF:
                continue
            outdir.mkdir(parents=True, exist_ok=True)
            name = hashlib.sha1(c["url"].encode()).hexdigest()[:10] + ".pdf"
            (outdir / name).write_bytes(data)
            result["docs"].append({"url": c["url"], "file": str((outdir / name).relative_to(ROOT)), "bytes": len(data)})
        except Exception as e:  # noqa: BLE001
            result["errors"].append(f"pdf {c['url']}: {type(e).__name__}")
    return result


def carry_agent_entries(old: dict, new: dict) -> dict:
    """A crawler rerun rewrites candidates/<oid>.json; keep documents the discovery agent registered."""
    have = {d["url"] for d in new.get("docs", [])}
    kept = [d for d in (old or {}).get("docs", []) if d.get("via") == "agent" and d.get("url") not in have]
    out = {**new, "docs": list(new.get("docs", [])) + kept} if kept else new
    if (old or {}).get("not_schedule"):
        out = {**out, "not_schedule": old["not_schedule"]}
    return out


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--state")
    g.add_argument("--oid")
    g.add_argument("--all", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    orgs = load_orgs()
    if args.oid:
        todo, scope = [orgs[args.oid]], args.oid
    elif args.state:
        todo, scope = [o for o in orgs.values() if o["state"] == args.state.upper()], args.state.upper()
    else:
        todo, scope = list(orgs.values()), "all"
    print(f"Checking {len(todo)} organizations ({scope})…", flush=True)

    (CACHE / "candidates").mkdir(parents=True, exist_ok=True)
    rows = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(discover, o): o for o in todo}
        for i, fut in enumerate(as_completed(futs), 1):
            o = futs[fut]
            try:
                res = fut.result()
            except Exception as e:  # noqa: BLE001
                res = {**o, "candidates": [], "docs": [], "errors": [f"crash: {e}"]}
            path = CACHE / "candidates" / f"{o['oid']}.json"
            try:
                old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            except json.JSONDecodeError:
                old = {}
            res = carry_agent_entries(old, res)
            path.write_text(json.dumps(res, indent=2), encoding="utf-8")
            best = res["candidates"][0] if res["candidates"] else None
            strong = [c for c in res["candidates"] if c["score"] >= 10]
            rows.append({"oid": o["oid"], "organization": o["organization"], "state": o["state"],
                         "strong_hits": len(strong), "pdfs_saved": len(res["docs"]),
                         "best_url": best["url"] if best and best["score"] >= 10 else "",
                         "error": res["errors"][0] if res["errors"] and not res["candidates"] else ""})
            mark = "✓" if res["docs"] else ("~" if strong else "·")
            print(f"[{i}/{len(todo)}] {mark} {o['organization'][:60]}", flush=True)

    out = CACHE / f"discover_{scope}.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (-r["pdfs_saved"], -r["strong_hits"], r["organization"])))
    n_pdf = sum(1 for r in rows if r["pdfs_saved"])
    n_strong = sum(1 for r in rows if r["strong_hits"] and not r["pdfs_saved"])
    print(f"\n{len(rows)} orgs: {n_pdf} with sliding-fee PDF saved (✓), {n_strong} with a likely page but no PDF (~), "
          f"{len(rows) - n_pdf - n_strong} nothing found (·). Summary: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
