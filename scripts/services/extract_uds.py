"""Yearly: turn HRSA's UDS workbooks (Table5) into services/uds.json.

    python3 scripts/services/extract_uds.py H80-2025.xlsx LAL-2025.xlsx

Download the workbooks from https://data.hrsa.gov/data/download (Health Centers → UDS Awardees and
Look-Alikes). Each organization maps to the services it reported patients (or pharmacy staff) for, or to
null when it withheld Table 5. The data is organization-wide, not per site. Needs openpyxl; the nightly
build never runs this.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "services" / "uds.json"

# (service key, UDS column code, a word the column's label must contain)
SERVICE_COLUMNS = [
    ("medical", "T5_L15_Cc", "Medical"),
    ("dental", "T5_L19_Cc", "Dental"),
    ("mental_health", "T5_L20_Cc", "Mental Health"),
    ("substance_use", "T5_L21_Cc", "Substance Use"),
    ("vision", "T5_L22d_Cc", "Vision"),
    ("pharmacy", "T5_L23_Ca", "Pharmacy"),
]
WITHHELD = {"---", "--"}


def _num(v) -> float:
    try:
        return float(str(v).strip().replace(",", ""))
    except ValueError:
        return 0.0


def services_from_rows(codes, labels, rows) -> dict:
    cols = []
    for key, code, word in SERVICE_COLUMNS:
        if code not in codes:
            raise ValueError(f"UDS Table5 has no column {code} ({key}); HRSA changed the layout")
        i = codes.index(code)
        if word.lower() not in str(labels[i] or "").lower():
            raise ValueError(f"UDS Table5 column {code} is labelled {labels[i]!r}, expected {word!r}")
        cols.append((key, i))
    out = {}
    for r in rows:
        oid = r[0]
        if oid is None or str(oid).strip() in WITHHELD:
            continue
        vals = [(key, r[i] if i < len(r) else None) for key, i in cols]
        if any(v is not None and str(v).strip() in WITHHELD for _, v in vals):
            out[str(oid).strip()] = None
            continue
        out[str(oid).strip()] = [key for key, v in vals if v is not None and _num(v) > 0]
    return out


def merge(*dicts) -> dict:
    out = {}
    for d in dicts:
        for oid, svc in d.items():
            if svc is not None or oid not in out:
                out[oid] = svc
    return out


def read_workbook(path):
    import openpyxl  # only this yearly script needs it

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    it = wb["Table5"].iter_rows(values_only=True)
    codes, labels = list(next(it)), list(next(it))
    return services_from_rows(codes, labels, it)


def main(argv) -> None:
    if not argv:
        raise SystemExit(__doc__)
    years = {m.group(0) for p in argv for m in [re.search(r"(19|20)\d\d", Path(p).name)] if m}
    if len(years) != 1 or any(not re.search(r"(19|20)\d\d", Path(p).name) for p in argv):
        raise SystemExit(f"All workbooks must be from the same year (got {sorted(years) or 'none'})")
    orgs = merge(*(read_workbook(p) for p in argv))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"year": int(years.pop()), "source": [Path(p).name for p in argv],
                               "orgs": orgs}, sort_keys=True, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    withheld = sum(v is None for v in orgs.values())
    print(f"{len(orgs)} organizations, {withheld} withheld ({withheld / max(len(orgs), 1):.0%}) -> {OUT}")
    for key, _, _ in SERVICE_COLUMNS:
        print(f"  {key}: {sum(1 for v in orgs.values() if v and key in v)}")


if __name__ == "__main__":
    main(sys.argv[1:])
