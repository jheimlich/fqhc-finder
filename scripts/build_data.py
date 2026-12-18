#!/usr/bin/env python3
"""
Build the static data files that power the FQHC finder.

Sources (both public domain / open data, no API key needed):
  * HRSA "Health Center Service Delivery and Look-Alike Sites" CSV (refreshed daily by HRSA)
  * U.S. Census Bureau ZCTA Gazetteer (ZIP code centroids) and Place Gazetteer (towns without a health center)

Output (all under public/data/):
  meta.json               build date, counts, source URLs
  cells/<lat>_<lon>.json  sites bucketed into 1-degree grid cells (client loads only nearby cells)
  zips/<3-digit>.json     ZIP -> [lat, lon], sharded by ZIP prefix
  places/<letter>.json    "Place, ST" -> [lat, lon] for Census places that aren't health-center cities (search only)
  cities.json             "City, ST" -> [lat, lon] (centroid of health center sites in that city)
Then scripts/build_pages.py writes the state, city and center pages and sitemap.xml under public/.

Usage:  python3 scripts/build_data.py            (downloads fresh sources)
        python3 scripts/build_data.py --cache    (reuse files already in .cache/)
Standard library only.
"""
import csv
import io
import json
import math
import re
import shutil
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "data"
CACHE = ROOT / ".cache"

HRSA_URL = "https://data.hrsa.gov/DataDownload/DD_Files/Health_Center_Service_Delivery_and_LookAlike_Sites.csv"
ZCTA_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_zcta_national.zip"
PLACE_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_place_national.zip"

SETTING_CODES = {
    "Freestanding": "",
    "Co-located with School": "school",
    "Co-located with Hospital": "hospital",
    "Co-located with another organization": "colocated",
    "Co-located with a Domestic Violence Shelter": "shelter",
    "Unknown": "",
}
LOCATION_CODES = {"Permanent": "", "Seasonal": "seasonal", "Mobile": "mobile"}


def fetch(url: str, name: str, use_cache: bool) -> bytes:
    CACHE.mkdir(exist_ok=True)
    path = CACHE / name
    if use_cache and path.exists():
        return path.read_bytes()
    print(f"Downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "fqhc-finder-build/1.0"})
    # HRSA's server occasionally refuses a request (seen: one-off HTTP 403 in a Cloudflare build), so retry.
    for attempt, wait in enumerate((30, 90, None), start=1):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            break
        except (urllib.error.URLError, TimeoutError) as e:
            if wait is None:
                raise
            print(f"  attempt {attempt} failed ({e}); retrying in {wait}s")
            time.sleep(wait)
    path.write_bytes(data)
    return data


def load_zips(raw_zip: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        name = next(n for n in zf.namelist() if n.endswith(".txt"))
        text = zf.read(name).decode("utf-8")
    zips = {}
    for i, line in enumerate(text.splitlines()):
        if i == 0 or not line.strip():
            continue
        parts = [p.strip() for p in line.split("\t")]
        zips[parts[0]] = [round(float(parts[5]), 4), round(float(parts[6]), 4)]
    return zips


PLACE_SUFFIX = re.compile(
    r"\s+(?:city and borough|zona urbana|comunidad|CDP|city|town|village|borough|municipality|township|"
    r"(?:metropolitan |metro |consolidated |unified |urban county )?government(?: \(balance\))?|\(balance\))$")


def fold_place(s: str) -> str:
    """Same as normPlace in public/app.js: accents folded, lowercase, letters, commas and single spaces."""
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z, ]", "", s)).strip()


def place_shards(text: str, existing: set) -> dict:
    """Census place gazetteer -> {first letter: {"Name, ST": [lat, lon]}}. Places whose name already is a
    health-center city (compared folded, so HRSA's "Mcallen" matches "McAllen") are left to cities.json."""
    taken = {fold_place(k) for k in existing}
    shards = defaultdict(dict)
    for i, line in enumerate(text.splitlines()):
        parts = [p.strip() for p in line.split("\t")]
        if i == 0 or len(parts) < 12:
            continue
        name = PLACE_SUFFIX.sub("", parts[3]).strip()
        key = f"{name}, {parts[0]}"
        folded = fold_place(key)
        if not folded[:1].isalpha() or folded in taken:
            continue
        taken.add(folded)
        shards[folded[0]][key] = [round(float(parts[10]), 4), round(float(parts[11]), 4)]
    return {k: dict(sorted(v.items())) for k, v in sorted(shards.items())}


def load_places(raw_zip: bytes, existing: set) -> dict:
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        name = next(n for n in zf.namelist() if n.endswith(".txt"))
        return place_shards(zf.read(name).decode("utf-8"), existing)


def clean_url(u: str) -> str:
    u = (u or "").strip()
    if not u or u.lower() in {"n/a", "na", "none"}:
        return ""
    if not u.lower().startswith(("http://", "https://")):
        u = "https://" + u
    return u


def is_placeholder_phone(p: str) -> bool:
    """HRSA fills unknown numbers with things like (606) 000-0000 or (999) 999-9999: the last 7 digits all 0 or
    all 9, or area code 000 or 999. Only the first 10 digits count (an extension may follow)."""
    digits = "".join(ch for ch in (p or "") if ch.isdigit())
    if digits.startswith("1") and len(digits) >= 11:
        digits = digits[1:]
    if len(digits) < 10:
        return False
    area, local = digits[:3], digits[3:10]
    return area in ("000", "999") or local in ("0000000", "9999999")


def clean_phone(p: str) -> str:
    if is_placeholder_phone(p):
        return ""  # no Call button; Directions still shows
    digits = "".join(ch for ch in (p or "") if ch.isdigit())
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) == 10:
        return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
    return (p or "").strip()


def title_case(s: str) -> str:
    """HRSA org names are often ALL CAPS; soften them for display."""
    s = (s or "").strip()
    if s.isupper():
        small = {"of", "and", "the", "for", "in", "at", "de", "del", "la", "y"}
        # Short words that look like acronyms but are ordinary words in place names.
        common = {"west", "east", "park", "hill", "glen", "mill", "town", "city", "bend", "ford",
                  "well", "help", "hope", "life", "sky", "lynn", "york", "port", "fort", "mt", "st", "cent", "ctr", "dr", "rd", "hwy", "blvd", "ln"}
        words = s.lower().split()
        out = []
        for i, w in enumerate(words):
            letters = "".join(ch for ch in w if ch.isalpha())
            vowels = sum(ch in "aeiouy" for ch in letters)
            if w in {"inc", "inc.", "llc", "pc"}:
                out.append(w.capitalize() if w.startswith("inc") else w.upper())
            elif letters and letters not in common and letters not in small and (
                    vowels == 0 or (len(letters) == 4 and vowels == 1)):
                out.append(w.upper())  # acronyms like CHC, UNHS, MHC
            elif i > 0 and w in small:
                out.append(w)
            else:
                out.append(w[:1].upper() + w[1:])
        return " ".join(out)
    return s


def main():
    use_cache = "--cache" in sys.argv
    zips = load_zips(fetch(ZCTA_URL, "zcta.zip", use_cache))
    raw = fetch(HRSA_URL, "sites.csv", use_cache).decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(raw)))

    cells = defaultdict(list)
    city_pts = defaultdict(list)
    approx = skipped = 0

    for r in rows:
        if r.get("Site Status Description", "Active") != "Active":
            continue
        zip5 = (r["Site Postal Code"] or "")[:5]
        try:
            lat = float(r["Geocoding Artifact Address Primary Y Coordinate"])
            lon = float(r["Geocoding Artifact Address Primary X Coordinate"])
            is_approx = False
        except ValueError:
            if zip5 in zips:
                lat, lon = zips[zip5]
                is_approx = True
                approx += 1
            else:
                skipped += 1
                continue

        hours = r.get("Operating Hours per Week") or ""
        try:
            hours = round(float(hours))
        except ValueError:
            hours = None

        site = {
            "id": r["BPHC Assigned Number"],
            "n": title_case(r["Site Name"]),
            "o": title_case(r["Health Center Name"]),
            "oid": r["BHCMIS Organization Identification Number"],
            "a": r["Site Address"].strip(),
            "c": r["Site City"].strip(),
            "s": r["Site State Abbreviation"].strip(),
            "z": zip5,
            "p": clean_phone(r["Site Telephone Number"]),
            "w": clean_url(r["Site Web Address"]),
            "y": round(lat, 5),
            "x": round(lon, 5),
        }
        if hours:
            site["h"] = hours
        flags = [f for f in (
            SETTING_CODES.get(r["Health Center Service Delivery Site Location Setting Description"], ""),
            LOCATION_CODES.get(r["Health Center Location Type Description"], ""),
            "lookalike" if "Look-Alike" in r["Health Center Type"] else "",
            "approx" if is_approx else "",
        ) if f]
        if flags:
            site["f"] = flags

        cells[f"{math.floor(lat)}_{math.floor(lon)}"].append(site)
        if "mobile" not in flags and not is_approx:
            city_pts[f"{site['c'].title()}, {site['s']}"].append((lat, lon))

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "cells").mkdir(parents=True)
    (OUT / "zips").mkdir(parents=True)
    (OUT / "places").mkdir(parents=True)

    def dump(path: Path, obj):
        path.write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    for key, sites in cells.items():
        dump(OUT / "cells" / f"{key}.json", sites)

    shards = defaultdict(dict)
    for z, pt in zips.items():
        shards[z[:3]][z] = pt
    for prefix, d in shards.items():
        dump(OUT / "zips" / f"{prefix}.json", d)

    cities = city_index(city_pts)
    dump(OUT / "cities.json", cities)
    for letter, shard in load_places(fetch(PLACE_URL, "place.zip", use_cache), set(cities)).items():
        dump(OUT / "places" / f"{letter}.json", shard)

    pricing = build_pricing({s["oid"] for v in cells.values() for s in v})
    dump(OUT / "pricing.json", pricing)
    services = load_services({s["oid"] for v in cells.values() for s in v})
    dump(OUT / "services.json", services)
    dump(OUT / "fpg.json", json.loads((ROOT / "pricing" / "fpg.json").read_text(encoding="utf-8")))

    total = sum(len(v) for v in cells.values())
    dump(OUT / "meta.json", {
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sites": total,
        "organizations": len({s["oid"] for v in cells.values() for s in v}),
        "pricing_orgs": len(pricing),
        "services_orgs": sum(1 for v in services["orgs"].values() if v),
        "cells": sorted(cells.keys()),
        "sources": {"hrsa": HRSA_URL, "zcta": ZCTA_URL, "places": PLACE_URL},
    })
    import build_pages  # noqa: E402  (scripts/ is on sys.path when run as a script)
    # No build date on the pages: unchanged pages keep the same bytes, so nightly deploys upload only changes.
    build_pages.build(ROOT / "public", [s for v in cells.values() for s in v], pricing, cities,
                      services=services)
    print(f"Wrote {total} sites in {len(cells)} cells ({approx} placed at ZIP centroid, {skipped} skipped), "
          f"{len(zips)} ZIPs, {len(cities)} cities, {len(pricing)} verified fee schedules, "
          f"{sum(1 for v in services['orgs'].values() if v)} orgs with services -> {OUT}")


def city_index(city_pts: dict) -> dict:
    """"City, ST" -> centroid [lat, lon], sorted. Keys with a blank city (", FM") are skipped: a search with no
    letters would otherwise match them."""
    return {
        k: [round(sum(p[0] for p in v) / len(v), 4), round(sum(p[1] for p in v) / len(v), 4)]
        for k, v in sorted(city_pts.items())
        if k.rsplit(",", 1)[0].strip()
    }


def load_services(known_oids: set) -> dict:
    """services/uds.json (made yearly by scripts/services/extract_uds.py), limited to orgs we list."""
    p = ROOT / "services" / "uds.json"
    if not p.exists():
        return {"year": None, "orgs": {}}
    d = json.loads(p.read_text(encoding="utf-8"))
    return {"year": d.get("year"), "orgs": {k: v for k, v in sorted(d["orgs"].items()) if k in known_oids}}


def is_stale(effective, fpg_year: int, today) -> bool:
    """'May be out of date': effective date over ~15 months old, or last year's poverty guidelines.
    New guidelines count from Feb 15 (HHS publishes them in mid/late January)."""
    current_fpg_year = today.year if (today.month, today.day) >= (2, 15) else today.year - 1
    return (today - effective).days > 456 or fpg_year < current_fpg_year


def build_pricing(known_oids: set) -> dict:
    """Publish only verified, valid records from pricing/data/. Drafts are never published."""
    sys.path.insert(0, str(ROOT / "scripts" / "pricing"))
    from validate import check  # noqa: E402

    out = {}
    today = datetime.now(timezone.utc).date()
    for f in sorted((ROOT / "pricing" / "data").glob("*.json")):
        rec = json.loads(f.read_text(encoding="utf-8"))
        errs = check(rec, published=True)
        if errs or rec["oid"] != f.stem:
            raise SystemExit(f"Refusing to build: {f} is invalid: {errs or 'file name != oid'}")
        if rec["oid"] not in known_oids:
            print(f"warning: {f.name} oid not in current HRSA data; skipped")
            continue
        out[rec["oid"]] = {
            "tiers": [t["max_fpg"] for t in rec["tiers"]],
            "fees": [{k: v for k, v in fee.items() if k in ("service", "item", "primary", "type", "types", "amounts", "unit", "note")}
                     for fee in rec["fees"]],
            "effective": rec["effective"],
            "fpg_year": rec["fpg_year"],
            "source": rec["source_url"],
            "verified_on": rec["verified_on"],
            "stale": is_stale(datetime.fromisoformat(rec["effective"]).date(), rec["fpg_year"], today),
            "source_kind": rec.get("source_kind", "center_site"),
        }
    return out


if __name__ == "__main__":
    main()
