# Pricing Phase 1: Two-Pass Transcription, Checks, and Batch Report — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the PDFs `discover.py` already downloads into draft fee-schedule records using two independent Claude passes, automatic comparison and rule checks, and a batch report that lists clean drafts and real concerns — then prove accuracy on Tennessee.

**Architecture:** A small model-backend interface (`backends.py`) runs each pass through the owner's Claude Code subscription (`claude -p` with a JSON schema). `transcribe.py` drives a batch (one state or one oid), keeps per-oid state in `.cache/pricing/runs/` so a usage-limit stop can resume, and hands both passes to `compare.py` and `rules.py`. `report.py` writes a Markdown + JSON report. `accuracy.py` checks the pipeline against the human-verified records. Schema/validator/build/site changes support the new provenance fields and the stronger staleness flag. A FOIA request draft is added for the owner to file.

**Tech Stack:** Python 3.12+ standard library only (pipeline and build); `claude` CLI (Claude Code 2.1.339+) for model work; `unittest` for tests; vanilla JS in `public/app.js`.

**Spec:** `docs/superpowers/specs/2026-12-08-pricing-coverage-design.md` (phase 1 plus the FOIA draft, schema changes and staleness change). Phases 2–5 (approval PR workflow, discovery agent, freshness jobs, submissions) and the API backend get their own plans.

## Global Constraints

- Standard library only for everything under `scripts/` (no pip installs). `scripts/build_data.py` and `scripts/cf_build.sh` must not gain any dependency.
- Tests: `unittest`, under `tests/pricing/`, run with `python3 -m unittest discover -s tests -t .` from the repo root. Each test module puts `scripts/pricing` on `sys.path` itself. Tests never call the real `claude` CLI or the network.
- Drafts never reach the site; `validate.py` stays the hard gate; published records live only in `pricing/data/`.
- Model backend default: `claude-code`, model alias `opus`. Invocation: `claude -p <prompt> --output-format json --json-schema <schema-json> --allowedTools Read --no-session-persistence --model opus`, run with `cwd` = repo root.
- Batches must be resumable: a pass already saved for an oid is never re-run unless `--fresh` is given.
- Headline sanity limit: `HEADLINE_LIMIT = 100` dollars (any `primary` flat amount above it is a concern).
- Staleness: shown as "may be out of date" when `effective` is more than 456 days old **or** `fpg_year` is behind the current guideline year, where the current guideline year is `today.year` on or after Feb 15 and `today.year - 1` before it.
- Commits use the repo-local noreply email (already configured). Never commit `.cache/`.
- Copy rules from `pricing/README.md` still hold: always source link + schedule year + "confirm with the center"; never imply anyone is turned away.

## Review Focus

1. **The `claude` CLI fails mid-batch** (usage limit reached, non-JSON output, non-zero exit): the batch stops cleanly, keeps finished passes, prints how to resume, exits with code 3; rerunning the same command skips finished work. → tests in Task 2 and Task 5.
2. **An organization has no PDF at all** (no candidates, or only HTML pages): it appears in the report under "No document (needs discovery)" and the batch continues. → test in Task 5.
3. **`null` amounts** ("not offered in this tier"): comparison and the monotonic rule skip nulls instead of crashing or flagging. → tests in Tasks 3 and 4.
4. **Rerun on an organization that is already published with identical numbers**: no new draft is written; the report lists it as "unchanged". If numbers differ, a draft is written with a `changes_published` concern. → test in Task 5.
5. **The model returns a malformed record** (amounts count ≠ tiers, unknown service, wrong oid): it becomes a `invalid_record` concern in the report, never a crash; `oid` and `organization` are always overwritten from the batch's own data. → test in Task 5.

---

## File Structure

| File | Responsibility |
|---|---|
| `scripts/pricing/concerns.py` (create) | `Concern` dataclass shared by compare/rules/report |
| `scripts/pricing/backends.py` (create) | Model backend interface + `ClaudeCodeBackend`; `UsageLimitReached`, `BackendError` |
| `scripts/pricing/prompts.py` (create) | Pass-1 and pass-2 prompt builders; `EXTRACTION_SCHEMA` |
| `scripts/pricing/compare.py` (create) | Pass-vs-pass comparison; draft-vs-verified comparison |
| `scripts/pricing/rules.py` (create) | Rule checks beyond `validate.py` |
| `scripts/pricing/report.py` (create) | Batch report writer (Markdown + JSON) |
| `scripts/pricing/transcribe.py` (create) | Batch CLI: load candidates, run passes, merge, check, write drafts + report |
| `scripts/pricing/accuracy.py` (create) | Accuracy gate CLI |
| `scripts/pricing/validate.py` (modify) | New fields: `source_sha256`, `source_kind`, `found_on`; `verified_by` formats |
| `pricing/schema.json` (modify) | Same fields documented |
| `scripts/build_data.py:221-251` (modify) | Staleness rule; pass `source_kind` to the site |
| `public/app.js:46,87,159` (modify) | "From HRSA records" label |
| `docs/foia/hrsa-sfds-request.md` (create) | FOIA request draft |
| `pricing/README.md` (modify) | Document the new pipeline commands |
| `tests/pricing/test_*.py` (create) | One test module per script above |

---

### Task 1: Schema fields, validator, staleness rule, and HRSA label

**Files:**
- Modify: `scripts/pricing/validate.py` (constants at lines 19-25; `check()`)
- Modify: `pricing/schema.json`
- Modify: `scripts/build_data.py` (`build_pricing`, lines ~221-251)
- Modify: `public/app.js` (strings at lines 46 and 87; render at line 159)
- Test: `tests/pricing/test_validate.py`, `tests/pricing/test_build_pricing.py`

**Interfaces:**
- Produces: `validate.check(rec: dict, published: bool) -> list[str]` (unchanged signature) accepting optional `source_sha256` (64 lowercase hex), `source_kind` (`center_site` | `hrsa_foia` | `submission`), `found_on` (http(s) URL); `verified_by` must match `^[A-Za-z0-9-]{1,39}$` or `^employee:[a-z0-9.-]+\.[a-z]{2,}$`.
- Produces: `build_data.is_stale(effective: date, fpg_year: int, today: date) -> bool`; site pricing entries gain `"source_kind"` (default `"center_site"`).

- [ ] **Step 1: Write failing tests**

```python
# tests/pricing/test_validate.py
BASE = <a minimal valid draft dict: 1 tier {max_fpg:100}, 1 flat fee row, all REQUIRED fields>
def test_accepts_new_provenance_fields():
    rec = {**BASE, "source_sha256": "a"*64, "source_kind": "hrsa_foia", "found_on": "https://x.org/fees"}
    assert check(rec, published=False) == []
def test_rejects_bad_source_kind():      assert any("source_kind" in e for e in check({**BASE, "source_kind": "web"}, False))
def test_rejects_bad_sha():              assert any("source_sha256" in e for e in check({**BASE, "source_sha256": "xyz"}, False))
def test_rejects_non_url_found_on():     assert any("found_on" in e for e in check({**BASE, "found_on": "x.org"}, False))
def test_verified_by_formats():
    pub = {**BASE, "status": "verified", "verified_on": "2026-12-08"}
    assert check({**pub, "verified_by": "jheimlich"}, True) == []
    assert check({**pub, "verified_by": "employee:christcommunityhealth.org"}, True) == []
    assert any("verified_by" in e for e in check({**pub, "verified_by": "employee:nodot"}, True))

# tests/pricing/test_build_pricing.py
def test_stale_by_age():           assert is_stale(date(2025,1,1), 2026, date(2026,12,8)) is True     # >456 days
def test_fresh():                  assert is_stale(date(2026,7,22), 2026, date(2026,12,8)) is False
def test_stale_by_fpg_after_feb15():  assert is_stale(date(2026,7,22), 2026, date(2027,2,15)) is True
def test_not_stale_by_fpg_before_feb15(): assert is_stale(date(2026,7,22), 2026, date(2027,2,14)) is False
```

- [ ] **Step 2: Run and confirm they fail**

Run: `python3 -m unittest discover -s tests -t . -v`
Expected: FAIL / ImportError for `is_stale`; validator tests fail on unknown fields.

- [ ] **Step 3: Implement**

`validate.py`: add the three keys to `TOP_KEYS`; add the checks above; `verified_by` format check applies whenever the key is present. `schema.json`: add the three properties with descriptions from the spec, and a `pattern` on `verified_by` matching the two formats (`^([A-Za-z0-9-]{1,39}|employee:[a-z0-9.-]+\.[a-z]{2,})$`). `build_data.py`: add `is_stale()` per Global Constraints and use it for `"stale"`; add `"source_kind": rec.get("source_kind", "center_site")` to each site entry. `app.js`: add string `fromHrsa: (y) => \`From HRSA records (${y} schedule)\`` (en) and `fromHrsa: (y) => \`Según registros de HRSA (escala ${y})\`` (es); at line 159 use `fromHrsa` when `sched.source_kind === "hrsa_foia"`, else `fromSchedule`.

- [ ] **Step 4: Run tests and the full gate**

Run: `python3 -m unittest discover -s tests -t . -v && python3 scripts/pricing/validate.py && python3 scripts/build_data.py --cache`
Expected: all tests PASS; `2/2 records valid`; build line ends `2 verified fee schedules -> …/public/data`.

- [ ] **Step 5: Commit**

```bash
git add scripts/pricing/validate.py pricing/schema.json scripts/build_data.py public/app.js tests/
git commit -m "Pricing schema: provenance fields, employee verification format, fpg-year staleness, HRSA label"
```

---

### Task 2: Concerns and the Claude Code backend

**Files:**
- Create: `scripts/pricing/concerns.py`, `scripts/pricing/backends.py`
- Test: `tests/pricing/test_backends.py`

**Interfaces:**
- Produces: `@dataclass Concern(oid: str, code: str, message: str, row: str | None = None, values: list | None = None)` with `to_dict() -> dict`.
- Produces: `class BackendError(Exception)`, `class UsageLimitReached(BackendError)`.
- Produces: `class PassResult(TypedDict): output: dict; cost_usd: float`.
- Produces: `class ClaudeCodeBackend(model: str = "opus", runner=subprocess.run)` with `run(prompt: str, schema: dict) -> PassResult`.
- Produces: `get_backend(name: str, model: str) -> ClaudeCodeBackend` (raises `ValueError` for anything but `"claude-code"`; message says the API backend comes in a later plan).

- [ ] **Step 1: Write failing tests** (inject a fake `runner` returning `CompletedProcess`)

```python
def test_returns_structured_output_and_cost():
    out = json.dumps({"type":"result","is_error":False,"structured_output":{"a":1},"total_cost_usd":0.12})
    r = ClaudeCodeBackend(runner=fake(stdout=out)).run("p", {"type":"object"})
    assert r == {"output": {"a": 1}, "cost_usd": 0.12}
def test_falls_back_to_result_text_json():
    out = json.dumps({"is_error":False,"result":"{\"a\": 2}","total_cost_usd":0})
    assert ClaudeCodeBackend(runner=fake(stdout=out)).run("p", {})["output"] == {"a": 2}
def test_usage_limit_raises():
    out = json.dumps({"is_error":True,"result":"Claude usage limit reached. Your limit will reset at 5pm"})
    with self.assertRaises(UsageLimitReached): ClaudeCodeBackend(runner=fake(stdout=out)).run("p", {})
def test_nonzero_exit_or_garbage_raises_backend_error():
    with self.assertRaises(BackendError): ClaudeCodeBackend(runner=fake(stdout="oops", code=1)).run("p", {})
def test_command_line():
    calls = []; ClaudeCodeBackend(runner=recording(calls, ok_json)).run("PROMPT", {"type":"object"})
    argv = calls[0]
    assert argv[:3] == ["claude", "-p", "PROMPT"]
    for flag in ["--output-format", "json", "--json-schema", "--allowedTools", "Read", "--no-session-persistence", "--model", "opus"]:
        assert flag in argv
```

- [ ] **Step 2: Run and confirm they fail** — `python3 -m unittest tests.pricing.test_backends -v` → ImportError.

- [ ] **Step 3: Implement** `concerns.py` and `backends.py`. Usage-limit detection: `is_error` true and `result` text matches `/usage limit|rate limit|limit will reset/i`. Timeout 600 s per call (`subprocess.TimeoutExpired` → `BackendError`). `cwd` = repo root.

- [ ] **Step 4: Run tests** — PASS.

- [ ] **Step 5: Smoke test against the real CLI (manual, costs a little subscription usage)**

Run: `python3 -c "import sys; sys.path.insert(0,'scripts/pricing'); from backends import get_backend; print(get_backend('claude-code','opus').run('Reply with {\"ok\": true}', {'type':'object','properties':{'ok':{'type':'boolean'}},'required':['ok']}))"`
Expected: `{'output': {'ok': True}, 'cost_usd': <number>}`. If `structured_output` is absent in this CLI version, the fallback path must handle it; adjust the parser and its test, not the schema.

- [ ] **Step 6: Commit** — `git add scripts/pricing/concerns.py scripts/pricing/backends.py tests/pricing/test_backends.py && git commit -m "Pricing: Claude Code backend with usage-limit detection"`

---

### Task 3: Prompts, extraction schema, and comparison

**Files:**
- Create: `scripts/pricing/prompts.py`, `scripts/pricing/compare.py`
- Test: `tests/pricing/test_compare.py`, `tests/pricing/test_prompts.py`

**Interfaces:**
- Consumes: `Concern` (Task 2).
- Produces: `EXTRACTION_SCHEMA: dict` — JSON Schema for one pass's output: `{"record": <the fields of pricing/schema.json except status, verified_by, verified_on, extracted_by, retrieved, source_sha256, source_kind>, "review": {"chosen_doc": str (one of the given URLs), "effective_stated": bool, "fpg_base_seen": number|null (the printed 100%-FPG annual income for a 1-person household, if the document prints one), "omitted": [str] (parts of the document not captured, e.g. "page 2 pharmacy schedule")}}`.
- Produces: `build_prompt(pass_no: int, org: dict, docs: list[dict]) -> str` where `docs` items are `{"url": str, "file": str (repo-relative path), "found_on": str|None}`. Pass 1 and pass 2 use different wording and row-ordering instructions; neither mentions the other pass. Both tell the model to Read each file, pick the most recent schedule, transcribe only what is printed (never infer prices), use `null` for N/A cells, and mark exactly one `primary` row per service (the standard visit / exam).
- Produces: `normalize_item(s: str) -> str` (lowercase, punctuation → space, collapse whitespace).
- Produces: `compare_passes(oid: str, a: dict, b: dict) -> list[Concern]` where `a`/`b` are pass outputs (`{"record": …, "review": {"chosen_doc": …}}`); it compares the two `record`s and the two `review.chosen_doc` values. Codes: `source_mismatch`, `tier_mismatch`, `row_missing` (row in one pass only, matched by `(service, normalize_item(item))`), `amount_mismatch`, `type_mismatch`, `primary_mismatch`. Labels/notes/units are not compared.
- Produces: `compare_to_verified(draft: dict, verified: dict) -> tuple[list[str], list[str]]` → `(failures, notes)`. Failures: any difference in tier `max_fpg` list, or any verified row whose amounts+type are not found in some draft row with the same normalized item. Notes: differences in service mapping, row splitting, `primary` flags.

- [ ] **Step 1: Write failing tests**

```python
def test_identical_passes_no_concerns():       assert compare_passes("x", REC, copy.deepcopy(REC)) == []
def test_amount_mismatch_names_row_and_values():
    b = deepcopy(REC); b["record"]["fees"][0]["amounts"][1] = 49
    [c] = compare_passes("x", REC, b); assert (c.code, c.values) == ("amount_mismatch", [[36,48,60,72],[36,49,60,72]])
def test_null_amounts_compare_equal():  # Review Focus 3
    a = with_amounts(REC, [None, 10, 20, 30]); assert compare_passes("x", a, deepcopy(a)) == []
def test_item_wording_is_normalized():  # "Medical, Behavioral" == "medical behavioral"
def test_different_chosen_doc_is_concern():   assert codes(...) == ["source_mismatch"]
def test_verified_reproduced_with_different_split_is_not_failure():
    failures, notes = compare_to_verified(DRAFT_ONE_ROW_MEDICAL, VERIFIED_046560); assert failures == [] and notes
def test_verified_amount_difference_is_failure():
def test_prompts_differ_and_list_every_file():
    p1, p2 = build_prompt(1, ORG, DOCS), build_prompt(2, ORG, DOCS)
    assert p1 != p2 and all(d["file"] in p1 and d["file"] in p2 for d in DOCS)
```

Use `pricing/data/046560.json` as the `VERIFIED_046560` fixture (load from disk).

- [ ] **Step 2: Run and confirm they fail.**
- [ ] **Step 3: Implement `prompts.py` and `compare.py`.**
- [ ] **Step 4: Run tests** — PASS.
- [ ] **Step 5: Commit** — `git commit -m "Pricing: extraction schema, two-pass prompts, comparison"`

---

### Task 4: Rule checks

**Files:**
- Create: `scripts/pricing/rules.py`
- Test: `tests/pricing/test_rules.py`

**Interfaces:**
- Consumes: `Concern`; `validate.check`; `pricing/fpg.json`.
- Produces: `HEADLINE_LIMIT = 100`.
- Produces: `current_guideline_year(today: date) -> int` (same rule as `build_data.is_stale`; import nothing from `build_data`, duplicate the 2-line rule).
- Produces: `rule_checks(oid: str, record: dict, review: dict, ctx: dict) -> list[Concern]`, where `ctx = {"state": str, "websites": list[str], "found_on": str | None, "source_kind": str, "today": date, "fpg": dict (parsed fpg.json)}`.

Rules and codes (one test each; every message is plain English naming the row/value):

| Code | Fires when |
|---|---|
| `invalid_record` | `validate.check(record, published=False)` returns errors (message joins them) |
| `fpg_year_behind` | `record.fpg_year < current_guideline_year(today)` and `source_kind != "hrsa_foia"` |
| `fpg_income_mismatch` | `review.fpg_base_seen` is not null and ≠ `fpg[str(fpg_year)][region]["base"]` (region `AK`/`HI` by `ctx.state`, else `contiguous`); also fires if `fpg_year` missing from fpg.json |
| `no_effective_date` | `review.effective_stated` is false |
| `tier_bounds` | last tier `max_fpg` ≠ 200, or first tier `max_fpg` > 100 |
| `not_monotonic` | in a `flat` or `cost_plus` row a non-null amount is lower than an earlier non-null one; in a `percent_discount` row a later non-null value is higher |
| `headline_high` | a `primary` `flat` row has any non-null amount > `HEADLINE_LIMIT` |
| `off_domain_source` | host of `record.source_url` is not (a subdomain of) any host in `ctx.websites` (strip `www.`), not `hrsa.gov`, and the host of `ctx.found_on` is not on those domains either |
| `omitted_content` | `review.omitted` is non-empty |

- [ ] **Step 1: Write failing tests** — one per row above plus: `test_clean_record_has_no_concerns` using `pricing/data/046560.json` with `review = {"effective_stated": True, "fpg_base_seen": 15960, "omitted": []}`, `ctx.state="TN"`, `today=date(2026,12,8)`; `test_alaska_uses_ak_base` (`fpg_base_seen=19950`, state AK → no concern); `test_monotonic_skips_nulls` (`[None, 10, None, 20]` → no concern); `test_webflow_cdn_ok_when_found_on_own_site` (source on `cdn.prod.website-files.com`, `ctx.found_on` on `christcommunityhealth.org`, websites `["https://www.christcommunityhealth.org"]` → no concern).
- [ ] **Step 2: Run and confirm they fail.**
- [ ] **Step 3: Implement `rules.py`.**
- [ ] **Step 4: Run tests** — PASS.
- [ ] **Step 5: Commit** — `git commit -m "Pricing: rule checks"`

---

### Task 5: Batch driver, merge, drafts, and report

**Files:**
- Create: `scripts/pricing/transcribe.py`, `scripts/pricing/report.py`
- Create: `pricing/reports/.gitkeep`
- Test: `tests/pricing/test_transcribe.py`, `tests/pricing/test_report.py`

**Interfaces:**
- Consumes: Tasks 2–4; `.cache/pricing/candidates/<oid>.json` (fields `oid`, `organization`, `state`, `websites`, `candidates[{url, kind, via, score}]`, `docs[{url, file, bytes}]`) as written by `discover.py`.
- Produces: `docs_for(cand: dict) -> list[dict]` → `[{url, file, found_on}]` for each entry in `cand["docs"]`, `found_on` = the matching candidate's `via` when it is an http(s) URL, else `None`.
- Produces: `process_org(cand: dict, backend, run_dir: Path, today: date, fresh: bool = False) -> OrgResult`, where `OrgResult = {"oid", "organization", "status": "clean"|"concerns"|"unchanged"|"no_document"|"error", "concerns": list[Concern], "draft_path": str|None, "cost_usd": float, "headline": dict[service, list]}`.
  - Pass outputs are saved to `run_dir/<oid>.pass1.json` / `.pass2.json` immediately after each pass; existing files are reused unless `fresh`.
  - Merge: draft = pass-1 `record`, with `oid`/`organization` overwritten from `cand` (title-cased organization is fine), `status="draft"`, `retrieved=today`, `extracted_by="claude-code:opus x2"`, `source_url` = pass-1 `chosen_doc`, `found_on` from `docs_for`, `source_sha256` = sha256 of the chosen file, `source_kind="center_site"`.
  - If `pricing/data/<oid>.json` exists: same tiers and every row's amounts/type equal (via `compare_passes` on `{"record": draft, "review": {"chosen_doc": None}}` and `{"record": published, "review": {"chosen_doc": None}}`) → status `unchanged`, no draft; otherwise add `Concern(code="changes_published")`.
  - Draft written to `pricing/drafts/<oid>.json` (indent 2, trailing newline) whenever status is `clean` or `concerns` and the record passes `validate.check`; if it doesn't, status `concerns` with `invalid_record` and no draft file.
  - `BackendError` other than usage limit → status `error` with message; `UsageLimitReached` propagates.
- Produces: `main(argv) -> int` CLI: `transcribe.py (--state XX | --oid ID) [--backend claude-code] [--model opus] [--fresh]`. Run dir `.cache/pricing/runs/<scope>/`. On `UsageLimitReached`: write the report for what finished, print `Stopped: Claude usage limit reached. Re-run the same command after the reset; finished work is kept.`, return 3. Otherwise write the report and return 0.
- Produces: `write_report(scope: str, results: list[OrgResult], out_dir: Path, today: date) -> tuple[Path, Path]` writing `pricing/reports/<today>-<scope>.md` and `.json`. Markdown sections in this order: summary counts (clean / concerns / unchanged / no document / error, total model cost), "Ready to approve" (oid, organization, headline prices per service), "Concerns" (per oid: code, plain-English message, row, values), "No document (needs discovery)", "Errors". JSON: `{"scope", "date", "results": [OrgResult with concerns as dicts]}`.

- [ ] **Step 1: Write failing tests** with a `FakeBackend` returning canned pass outputs from a queue (and able to raise `UsageLimitReached` on call N), a temp repo dir for drafts/data/runs, and candidate fixtures:
  - `test_clean_org_writes_draft_and_report_lists_ready`
  - `test_disagreement_yields_concerns_and_still_writes_draft`
  - `test_no_pdf_is_no_document_and_batch_continues` (Review Focus 2)
  - `test_usage_limit_mid_batch_returns_3_and_resume_skips_done_passes` (Review Focus 1: second run's FakeBackend is called only for the missing passes)
  - `test_unchanged_published_record_writes_no_draft` and `test_changed_published_record_flags_changes_published` (Review Focus 4)
  - `test_malformed_model_record_is_invalid_record_concern_not_crash` and `test_oid_and_org_come_from_candidates` (Review Focus 5)
  - `test_report_sections_in_order_and_json_round_trips`
- [ ] **Step 2: Run and confirm they fail.**
- [ ] **Step 3: Implement `transcribe.py` and `report.py`** (paths derive from a module-level `ROOT` that tests override).
- [ ] **Step 4: Run all tests** — `python3 -m unittest discover -s tests -t . -v` → PASS.
- [ ] **Step 5: Real single-org run (manual, uses subscription)**

Run: `python3 scripts/pricing/transcribe.py --oid 046560`
Expected: exit 0; report `pricing/reports/2026-12-08-046560.md` (date = run day) shows status `unchanged` (or concerns naming specific rows). No file appears in `pricing/drafts/` if unchanged.

- [ ] **Step 6: Commit** — `git add scripts/pricing/transcribe.py scripts/pricing/report.py pricing/reports/.gitkeep tests/ && git commit -m "Pricing: resumable two-pass batch driver and report"`

---

### Task 6: Accuracy gate and Tennessee run

**Files:**
- Create: `scripts/pricing/accuracy.py`
- Modify: `pricing/README.md` (pipeline section: new commands, what a report means, how to resume)
- Test: `tests/pricing/test_accuracy.py`

**Interfaces:**
- Consumes: `process_org` / `compare_to_verified` / report JSON.
- Produces: `gate(verified_results: list[tuple[str, list[str], list[str]]], report: dict) -> dict` returning `{"verified_ok": bool, "agreement_rate": float, "docs": int, "cost_per_doc": float, "pass": bool}`. `agreement_rate` = share of results with a document whose concerns contain none of the pass-comparison codes (`source_mismatch`, `tier_mismatch`, `row_missing`, `amount_mismatch`, `type_mismatch`, `primary_mismatch`). `pass` = `verified_ok and agreement_rate >= 0.80`.
- Produces: CLI `accuracy.py --report pricing/reports/<file>.json`: for each record in `pricing/data/`, transcribe its source fresh into `.cache/pricing/runs/accuracy/` (download `source_url` with discover's `Site` if the file isn't cached), run `compare_to_verified`, print per-record failures/notes, then the gate summary and `PASS`/`FAIL`; exit 0 on pass, 1 on fail.

- [ ] **Step 1: Write failing tests** — `test_gate_passes_at_80_percent`, `test_gate_fails_when_verified_record_not_reproduced`, `test_gate_ignores_no_document_orgs_in_rate`.
- [ ] **Step 2: Run and confirm they fail.**
- [ ] **Step 3: Implement `accuracy.py`; update `pricing/README.md`.**
- [ ] **Step 4: Run tests** — PASS.
- [ ] **Step 5: Tennessee run (manual, uses subscription; may span a usage reset)**

Run: `python3 scripts/pricing/transcribe.py --state TN` (re-run after a reset if it exits 3), then `python3 scripts/pricing/accuracy.py --report pricing/reports/<date>-TN.json`
Expected: report lists every TN organization in one of the five sections; accuracy prints the gate and `PASS` or `FAIL` with reasons. Record cost per document in the report — it sets the API budget plan.

- [ ] **Step 6: Commit** — `git add scripts/pricing/accuracy.py pricing/README.md tests/ pricing/reports/ pricing/drafts/ && git commit -m "Pricing: accuracy gate; Tennessee batch report"`. Do **not** approve any draft here; approval stays with the owner.

---

### Task 7: FOIA request draft

**Files:**
- Create: `docs/foia/hrsa-sfds-request.md`

No code or tests. The document must contain, in plain language:
- Addressee: HRSA FOIA Office (submitted via the HHS/HRSA FOIA portal or FOIA.gov); placeholders for requester name and contact — **no personal details filled in**.
- Records requested: for every current Health Center Program awardee and look-alike, the Sliding Fee Discount Schedule(s) submitted as Attachment 10 of the most recent Service Area Competition (SAC) or SAC-AA application (or the equivalent attachment in a renewal/progress report), plus any updated schedule submitted since; identified by grant number and BHCMIS organization ID where available.
- Format: electronic copies (PDF as submitted); rolling release acceptable, Tennessee first if helpful.
- Fee category and fee-waiver request: non-commercial, public-interest; the records will be transcribed and published free at https://fqhc-finder.pages.dev under CC BY 4.0 to help low-income patients know what care costs.
- A note that the schedules are patient-facing pricing documents, so no confidential commercial information is expected; partial releases are welcome if anything is withheld.
- A short "how to file" checklist for the owner at the end.

- [ ] **Step 1: Write the document.**
- [ ] **Step 2: Check** — `grep -niE "vumc|@gmail|@" docs/foia/hrsa-sfds-request.md` returns nothing but placeholder text.
- [ ] **Step 3: Commit** — `git add docs/foia && git commit -m "FOIA request draft for HRSA sliding fee schedules"`

---

## Done when

- `python3 -m unittest discover -s tests -t .` passes; `validate.py` passes; `build_data.py --cache` builds.
- A Tennessee report exists and `accuracy.py` has printed its gate result (PASS lets the owner start phase 2/3 plans; FAIL means prompt iteration first).
- The FOIA draft is ready for the owner to file.
