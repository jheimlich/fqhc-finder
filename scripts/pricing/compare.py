"""Compare two independent transcriptions, or a draft against a human-verified record."""
import json
import re

from concerns import Concern
from validate import level_types


def normalize_item(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", str(s).lower())).strip()


def _rows(record: dict) -> dict:
    """(service, normalized item) -> list of rows. A list, because a schedule can repeat a label
    (e.g. same item, different unit); collapsing them would hide a disagreement."""
    out = {}
    for f in record.get("fees", []):
        out.setdefault((f.get("service"), normalize_item(f.get("item", ""))), []).append(f)
    return out


def _sorted(vals):
    return sorted(vals, key=lambda v: json.dumps(v))


def _tiers(record: dict) -> list:
    """Tier upper bounds, with "149.99%"-style bounds read as 150 (schedules print both ways)."""
    out = []
    for t in record.get("tiers", []):
        m = t.get("max_fpg")
        out.append(round(m) if isinstance(m, (int, float)) and abs(m - round(m)) <= 0.01 else m)
    return out


def compare_passes(oid: str, a: dict, b: dict) -> list[Concern]:
    """a and b are pass outputs: {"record": ..., "review": {"chosen_doc": ...}}. Labels, notes and units are ignored."""
    out = []
    da, db = a.get("review", {}).get("chosen_doc"), b.get("review", {}).get("chosen_doc")
    if da != db:
        out.append(Concern(oid, "source_mismatch", "The two transcriptions picked different documents.", values=[da, db]))
    ra, rb = a["record"], b["record"]
    if _tiers(ra) != _tiers(rb):
        out.append(Concern(oid, "tier_mismatch", "The income tiers (% of poverty level) differ.", values=[_tiers(ra), _tiers(rb)]))
    rows_a, rows_b = _rows(ra), _rows(rb)
    only_a, only_b = set(rows_a) - set(rows_b), set(rows_b) - set(rows_a)
    # Same single row (item, prices, type) filed under different services: one concern, not two missing rows.
    for ka in sorted(only_a, key=str):
        if len(rows_a[ka]) != 1:
            continue
        fa = rows_a[ka][0]
        kb = next((k for k in sorted(only_b, key=str) if k[1] == ka[1] and len(rows_b[k]) == 1
                   and rows_b[k][0].get("amounts") == fa.get("amounts") and level_types(rows_b[k][0]) == level_types(fa)), None)
        if kb:
            out.append(Concern(oid, "service_mismatch", "Same prices, but filed under different services.",
                               row=fa.get("item"), values=[ka[0], kb[0]]))
            only_a.discard(ka)
            only_b.discard(kb)
    for key in sorted(only_a | only_b, key=str):
        f = (rows_a.get(key) or rows_b.get(key))[0]
        which = "first" if key in rows_a else "second"
        out.append(Concern(oid, "row_missing", f"Row only in the {which} transcription ({key[0]}).", row=f.get("item")))
    for key in sorted(rows_a.keys() & rows_b.keys(), key=str):
        la, lb = rows_a[key], rows_b[key]
        item = la[0].get("item")
        if len(la) != len(lb):
            out.append(Concern(oid, "row_missing", f"Row appears {len(la)} time(s) in the first transcription and "
                               f"{len(lb)} in the second ({key[0]}).", row=item))
            continue
        am_a, am_b = _sorted([f.get("amounts") for f in la]), _sorted([f.get("amounts") for f in lb])
        if am_a != am_b:
            values = [am_a[0], am_b[0]] if len(la) == 1 else [am_a, am_b]
            out.append(Concern(oid, "amount_mismatch", f"Prices differ ({key[0]}).", row=item, values=values))
        # Per level, so a row with `types` matches a plain row only if every level has the same type.
        ty_a, ty_b = _sorted([level_types(f) for f in la]), _sorted([level_types(f) for f in lb])
        if ty_a != ty_b:
            out.append(Concern(oid, "type_mismatch", f"Fee type differs ({key[0]}).", row=item,
                               values=[ty_a[0], ty_b[0]] if len(la) == 1 else [ty_a, ty_b]))
        pr_a, pr_b = sorted(bool(f.get("primary")) for f in la), sorted(bool(f.get("primary")) for f in lb)
        if pr_a != pr_b:
            out.append(Concern(oid, "primary_mismatch", f"Disagree on whether this is the headline price ({key[0]}).",
                               row=item, values=[pr_a[0], pr_b[0]] if len(la) == 1 else [pr_a, pr_b]))
    return out


def compare_to_verified(draft: dict, verified: dict) -> tuple[list[str], list[str]]:
    """Failures: tiers differ, or a verified row's prices/type don't appear in the draft under the same item.
    Notes: service mapping, row splitting and headline choices that differ (for a person to judge)."""
    failures, notes = [], []
    if _tiers(draft) != _tiers(verified):
        failures.append(f"tiers differ: {_tiers(draft)} vs verified {_tiers(verified)}")
    draft_rows = draft.get("fees", [])
    draft_keys = _rows(draft)
    for v in verified.get("fees", []):
        item = normalize_item(v.get("item", ""))
        d = draft_keys.get((v.get("service"), item))
        # Same service + item must match exactly; only when the draft maps the row to another service
        # may any row with the same item reproduce it.
        candidates = d if d is not None else [r for r in draft_rows if normalize_item(r.get("item", "")) == item]
        if not any(r.get("amounts") == v.get("amounts") and level_types(r) == level_types(v) for r in candidates):
            # The printed label may be read differently (e.g. "Level Ill" for "Level III"); the same service with
            # identical prices and type still reproduces the row.
            relabeled = [r for r in draft_rows if not candidates and r.get("service") == v.get("service")
                         and r.get("amounts") == v.get("amounts") and level_types(r) == level_types(v)]
            if relabeled:
                notes.append(f"{v.get('service')}: label differs: {v.get('item')!r} vs {relabeled[0].get('item')!r}")
                continue
            failures.append(f"{v.get('service')}: {v.get('item')} {v.get('amounts')} not reproduced")
            continue
        if d is None:
            notes.append(f"{v.get('service')}: {v.get('item')} reproduced under a different service")
        elif not any(bool(r.get("primary")) == bool(v.get("primary")) for r in d):
            notes.append(f"{v.get('service')}: {v.get('item')} headline flag differs")
    verified_keys = _rows(verified)
    for key, rows in draft_keys.items():
        if key not in verified_keys:
            notes.append(f"extra draft row {key[0]}: {rows[0].get('item')}")
    return failures, notes
