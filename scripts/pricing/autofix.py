"""
Safe, deterministic fixes for a draft fee schedule, applied by verify.py before the verifier model looks at it.

  autofix(draft) -> (fixed_copy, ["what changed", ...])

Autofix never changes one number into a different number and never invents a price. It only:
  - rounds a tier bound up to the cutoff it plainly means: a last tier stored as 199-199.99 becomes 200
    (sliding fees run to 200% of poverty), and a bound stored as x.9-x.99 becomes x+1 (149.99 -> 150);
    printed thirds (133.33, 166.67) and whole numbers in the middle (119, 149) are left for a person;
  - blanks cells that break a row's order (a flat fee that drops as income rises, a discount that grows):
    the cells kept are the ones every longest in-order reading of the row agrees on, so an ambiguous pair
    ($100 then $88) is blanked together and a lone dip ($35 between $60 and $65) is blanked alone;
  - demotes an "Other" headline that would read "$0" at every level or "100% off".
A blank cell shows "ask the center" on the site.
"""
import copy
import math
from itertools import combinations

def _is_third(m: float) -> bool:
    """133.33, 166.67, 133.3...: a printed third of a percent, which is a real bound."""
    frac = m - math.floor(m)
    return any(abs(frac - x) < 0.01 for x in (1 / 3, 2 / 3))


def _round_tiers(d: dict, applied: list) -> None:
    tiers = d.get("tiers") or []
    for i, t in enumerate(tiers):
        m = t.get("max_fpg")
        if not isinstance(m, (int, float)) or isinstance(m, bool) or _is_third(m):
            continue
        new = None
        if i == len(tiers) - 1 and 199 <= m < 200:
            new = 200
        elif m != math.floor(m) and m - math.floor(m) >= 0.9:
            new = math.floor(m) + 1
        if new is None:
            continue
        nxt = tiers[i + 1].get("max_fpg") if i + 1 < len(tiers) else None
        if isinstance(nxt, (int, float)) and new >= nxt:
            continue
        t["max_fpg"] = new
        applied.append(f"tier {i + 1} upper bound {m:g}% -> {new}% (the cutoff it plainly means)")


def _keep_cells(vals: list, descending: bool) -> set:
    """Indexes of non-null cells that every longest in-order subsequence keeps."""
    idx = [i for i, v in enumerate(vals) if v is not None]

    def ordered(sub):
        xs = [vals[i] for i in sub]
        return all((b <= a) if descending else (b >= a) for a, b in zip(xs, xs[1:]))

    if ordered(idx):
        return set(idx)
    for n in range(len(idx) - 1, 0, -1):
        best = [set(c) for c in combinations(idx, n) if ordered(c)]
        if best:
            return set.intersection(*best)
    return set()


def _row_kind(f: dict):
    types = f.get("types")
    if isinstance(types, list) and len(set(types)) > 1:
        return None  # a row that changes type across levels (nominal fee, then % off): not comparable
    return types[0] if isinstance(types, list) and types else f.get("type")


def _fix_sequences(d: dict, applied: list) -> None:
    for i, f in enumerate(d.get("fees") or []):
        kind = _row_kind(f)
        vals = f.get("amounts")
        if kind is None or not isinstance(vals, list) or any(
                v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool)) for v in vals):
            continue
        keep = _keep_cells(vals, descending=(kind == "percent_discount"))
        blank = [j for j, v in enumerate(vals) if v is not None and j not in keep]
        if not blank:
            continue
        printed = ", ".join(f"level {j + 1} {vals[j]:g}" for j in blank)
        f["amounts"] = [None if j in blank else v for j, v in enumerate(vals)]
        applied.append(f"fees[{i}] {f.get('item', '')[:40]}: blanked out-of-sequence {printed}")
        d["notes"] = ((d.get("notes") or "") + f" {f.get('item', 'A row')}: printed amounts out of sequence"
                      f" ({printed}); left blank (ask the center).").strip()


def _fix_other_headline(d: dict, applied: list) -> None:
    for i, f in enumerate(d.get("fees") or []):
        if not f.get("primary") or f.get("service") != "other":
            continue
        vals = [v for v in f.get("amounts") or [] if v is not None]
        kinds = f.get("types") if isinstance(f.get("types"), list) else [f.get("type")] * len(f.get("amounts") or [])
        all_zero = vals and all(v == 0 for v in vals) and all(k != "percent_discount" for k in kinds)
        full_off = any(k == "percent_discount" and v == 100 for k, v in zip(kinds, f.get("amounts") or []))
        if all_zero or full_off:
            f.pop("primary")
            applied.append(f"fees[{i}] {f.get('item', '')[:40]}: no longer a headline "
                           f"(would read \"Other: {'$0' if all_zero else '100% off'}\")")


def autofix(draft: dict) -> tuple:
    d = copy.deepcopy(draft)
    applied: list = []
    _round_tiers(d, applied)
    _fix_sequences(d, applied)
    _fix_other_headline(d, applied)
    return d, applied
