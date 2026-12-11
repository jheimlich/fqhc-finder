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

# service key -> [(UDS column code, text its label must contain)]. A service is offered when any of its
# columns is > 0. Mental health and substance use also count patients seen by primary care and other
# staff (the "Selected Service Detail Addendum", lines 20a01-04 and 21a-h), e.g. medication for opioid
# use disorder given by a physician, which line 21 alone misses.
PATIENTS = "Patients (c)"
SERVICE_COLUMNS = [
    ("medical", [("T5_L15_Cc", "Medical")]),
    ("dental", [("T5_L19_Cc", "Dental")]),
    ("mental_health", [("T5_L20_Cc", "Mental Health")] + [(f"T5_L20a0{i}_Cc", PATIENTS) for i in range(1, 5)]),
    ("substance_use", [("T5_L21_Cc", "Substance Use")] + [(f"T5_L21{c}_Cc", PATIENTS) for c in "abcdefgh"]),
    ("vision", [("T5_L22d_Cc", "Vision")]),
    ("pharmacy", [("T5_L23_Ca", "Pharmacy")]),
]
# HRSA's workbook coversheet: "-" no data entry, "--" suppressed patient count between 1 and 15,
# "---" health center confidential data (withheld).
WITHHELD = "---"
SMALL_COUNT = "--"
NO_ENTRY = {"", "-"}


def _value(v, code, oid) -> float:
    """A cell as a number; "--" (1-15 patients) counts as 1. Anything unrecognised stops the script."""
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if s in NO_ENTRY:
        return 0.0
    if s == SMALL_COUNT:
        return 1.0
    try:
        return float(s.replace(",", ""))
    except ValueError:
        raise ValueError(f"UDS Table5 {code} for {oid} has unrecognised value {s!r}; check HRSA's markers") from None


def services_from_rows(codes, labels, rows) -> dict:
    cols = []
    for key, specs in SERVICE_COLUMNS:
        idx = []
        for code, word in specs:
            if code not in codes:
                raise ValueError(f"UDS Table5 has no column {code} ({key}); HRSA changed the layout")
            i = codes.index(code)
            label = str(labels[i] or "")
            if word.lower() not in label.lower() or (code.endswith("_Cc") and PATIENTS.lower() not in label.lower()):
                raise ValueError(f"UDS Table5 column {code} is labelled {labels[i]!r}, expected {word!r}")
            idx.append((code, i))
        cols.append((key, idx))
    out = {}
    for r in rows:
        oid = r[0]
        if oid is None or str(oid).strip() == WITHHELD:
            continue
        oid = str(oid).strip()
        cells = [(key, [(code, r[i] if i < len(r) else None) for code, i in idx]) for key, idx in cols]
        if any(v is not None and str(v).strip() == WITHHELD for _, vs in cells for _, v in vs):
            out[oid] = None
            continue
        out[oid] = [key for key, vs in cells if any(_value(v, code, oid) > 0 for code, v in vs)]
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
    for key, _ in SERVICE_COLUMNS:
        print(f"  {key}: {sum(1 for v in orgs.values() if v and key in v)}")


if __name__ == "__main__":
    main(sys.argv[1:])
