# Services Offered (UDS) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show which kinds of care each health center organization offers (medical, dental, mental health, substance use, vision, pharmacy). The data comes from HRSA's yearly UDS workbooks, and the line appears on static pages and search cards.

**Architecture:** A yearly local script turns the UDS Table5 sheets into a small committed `services/uds.json`. The nightly build (stdlib only) copies the organizations we list into `public/data/services.json` and passes them to `build_pages.py`. `public/app.js` loads the same file for search cards. Missing or withheld data always reads "not reported — call to ask"; nothing is filtered out.

**Tech Stack:** Python 3 (stdlib for the build; openpyxl only in the yearly extractor), vanilla JS, `unittest`, `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-10-uds-services-design.md`

## Global Constraints

- Services, in this fixed order and with these keys: `medical`, `dental`, `mental_health`, `substance_use`, `vision`, `pharmacy`.
- A service is offered when its column is > 0:
  - `T5_L15_Cc` medical
  - `T5_L19_Cc` dental
  - `T5_L20_Cc` mental health
  - `T5_L21_Cc` substance use
  - `T5_L22d_Cc` vision
  - `T5_L23_Ca` pharmacy (pharmacy personnel FTE)
- Withheld cells read `---` or `--`. An organization with withheld cells is stored as `null` (withheld), never as `[]`.
- The build stays Python stdlib only; openpyxl is imported only inside `scripts/services/extract_uds.py`.
- Never hide or filter a center because of services data.
- Copy:
  - EN label "Services". Names: Medical, Dental, Mental health, Substance use, Vision, Pharmacy. Note: "Offered somewhere in this organization; call to ask which locations." Source: "From the center's {year} report to HRSA." Unknown: "Services: not reported — call to ask."
  - ES label "Servicios". Names: Médico, Dental, Salud mental, Uso de sustancias, Visión, Farmacia. Note: "Se ofrecen en alguna clínica de esta organización; llame para preguntar en cuáles." Source: "Según el informe de {year} del centro a HRSA." Unknown: "Servicios: no informados — llame para preguntar."
- Commits use the GitHub noreply identity already configured and end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. Organization in the site file but absent from UDS (a new grantee) → "not reported" line, no crash. Covered by Tasks 2 and 3.
2. Organization that reported but has no service > 0 (stored as `[]`) → "not reported", never an empty "Services:". Covered by Tasks 2 and 3.
3. HRSA renames or moves a column → the extractor stops with an error naming the column; it never writes zeros. Covered by Task 1.
4. `services.json` fails to load in the browser → the services line is hidden, not "not reported" everywhere. Covered by Task 3.
5. The same organization appears in both H80 and LAL → a reported list wins over `null`. Covered by Task 1.

---

### Task 1: Yearly extractor

**Files:**
- Create: `scripts/services/__init__.py` (empty), `scripts/services/extract_uds.py`, `services/uds.json` (generated)
- Test: `tests/test_extract_uds.py`

**Interfaces:**
- Produces:
  - `SERVICE_COLUMNS: list[tuple[str, str, str]]`: (service key, column code, a word the label must contain: "Medical", "Dental", "Mental Health", "Substance Use", "Vision", "Pharmacy").
  - `services_from_rows(codes: list, labels: list, rows: Iterable[tuple]) -> dict[str, list[str] | None]`: pure; skips rows whose first cell is `None` or `---`.
  - `merge(*dicts) -> dict`: a list beats `None`.
  - `main(argv)`: CLI `python3 scripts/services/extract_uds.py H80-2025.xlsx LAL-2025.xlsx` writes `services/uds.json` as `{"year": 2025, "source": [<file names>], "orgs": {...}}` with sorted keys. The year comes from the file names, which must all share it, or the script exits non-zero.

- [ ] **Step 1: Write the failing tests** in `tests/test_extract_uds.py` (plain lists; no openpyxl needed):
  - `test_offered_when_positive`: a row with medical 120, dental 0, mental 5, SUD "0", vision None, pharmacy 1.5 gives `["medical", "mental_health", "pharmacy"]`.
  - `test_withheld_is_none`: a row whose service cells are `"---"` gives `None`.
  - `test_label_mismatch_fails`: a labels row with `T5_L19_Cc` labelled "Total Vision…" raises `ValueError` mentioning `T5_L19_Cc`.
  - `test_missing_column_fails`: no `T5_L22d_Cc` raises `ValueError`.
  - `test_skips_placeholder_rows`: a first cell of `None` or `"---"` is not in the output.
  - `test_merge_prefers_reported`: `merge({"A": None}, {"A": ["dental"]}) == {"A": ["dental"]}`, in both argument orders.
  - `test_year_mismatch_exits`: `main(["H80-2025.xlsx", "LAL-2024.xlsx"])` raises `SystemExit` before opening any file.
- [ ] **Step 2: Run them; they must fail.** Run `python3 -m unittest tests.test_extract_uds -v`. Expected: FAIL/ERROR, module not found.
- [ ] **Step 3: Implement `extract_uds.py`.** `main` reads the `Table5` sheet with `openpyxl.load_workbook(path, read_only=True, data_only=True)`: row 1 is the codes, row 2 the labels, then data. Number parsing: strings strip and `float()`; anything unparseable other than the withheld marks counts as 0.
- [ ] **Step 4: Run the tests; they must pass.** Expected: 7 tests OK.
- [ ] **Step 5: Generate the real file.**
  - Download `https://data.hrsa.gov/DataDownload/StaticDocuments/H80-2025.xlsx` and `LAL-2025.xlsx` into the scratchpad, then run the CLI.
  - Expected:
    - `services/uds.json` has `year` 2025 and more than 1,300 orgs;
    - roughly 40–60% `null`;
    - the script prints counts per service.
- [ ] **Step 6: Commit** `scripts/services/`, `services/uds.json` and `tests/test_extract_uds.py`, with the message "Services: yearly UDS extractor and 2025 data".

### Task 2: Build and static pages

**Files:**
- Modify: `scripts/build_data.py` (main: after pricing), `scripts/build_pages.py` (strings `T`, `Plan`, `card`, `center_page`, `render_pages`, `build`), `public/style.css` (one `.services` rule)
- Test: `tests/test_build_pages.py`, plus a new test for `load_services` in `tests/test_build_pages.py`

**Interfaces:**
- Consumes: `services/uds.json` from Task 1.
- Produces:
  - `build_data.load_services(known_oids: set) -> dict`, returning `{"year": int, "orgs": {oid: list | None}}`, restricted to `known_oids`. If the file is missing it returns `{"year": None, "orgs": {}}`. It is dumped to `public/data/services.json`.
  - `build_pages.services_line(lang: str, services: dict, oid: str) -> str`: a `<p class="services">…</p>` HTML string.
  - `render_pages(..., services=None)` and `build(..., services=None)`; services is stored as `plan.services`.

- [ ] **Step 1: Write the failing tests:**
  - `test_services_listed_on_center_page`: oid with `["medical", "dental"]`, year 2025. The EN center page contains "Medical · Dental", "call to ask which locations" and "2025 report to HRSA". The ES page contains "Médico · Dental".
  - `test_services_not_reported`: an oid with `None`, an oid with `[]`, and an oid absent from `orgs` all produce "Services: not reported — call to ask".
  - `test_services_on_city_cards_once_per_card_not_on_center_cards`: a city page card (show_org=True) has the line. Center page location cards don't repeat it; it appears once in the page head.
  - `test_load_services_filters_and_tolerates_missing`: given a temp `uds.json`, only known oids are kept; a missing file gives empty orgs.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_build_pages -v`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** Add the copy strings to `T["en"]` and `T["es"]` as `sv_<key>`, `sv_label`, `sv_note`, `sv_source`, `sv_unknown`. `services_line` uses them; `[]`, `None` and absent all use `sv_unknown`. Place it:
  - center page: in the page head, after the lede;
  - `card`: after the address, only when `show_org` is true.
- [ ] **Step 4: Run all Python tests** with `python3 -m unittest discover -s tests -t .`, then `python3 scripts/build_data.py --cache`. Expected: all OK. The build prints a services count. `public/data/services.json` exists; spot-check that `public/center/<an oid with dental>/index.html` shows the line.
- [ ] **Step 5: Commit** with the message "Services: show offered services on center and city pages".

### Task 3: Search cards (app.js)

**Files:**
- Modify: `public/app.js` (STRINGS en/es, the `init` Promise.all, `card`), `public/index.html` (card template: `<p class="services" hidden></p>` after `.addr`)
- Test: `tests/functions/services.test.mjs`

**Interfaces:**
- Consumes: `public/data/services.json` (`{year, orgs}`) from Task 2.
- Produces: `servicesText(svc, oid) -> string | null`: `null` when `svc` is null (the file failed to load); otherwise the line text, using the same copy as Task 2.

- [ ] **Step 1: Write the failing tests** in `services.test.mjs`, loading `servicesText` the same way `fees.test.mjs` grabs functions:
  - `lists_in_fixed_order`: `["dental", "medical"]` gives a string starting "Services: Medical · Dental" and containing "2025 report to HRSA".
  - `unknown_variants`: `null`, `[]` and an absent oid all give "Services: not reported — call to ask".
  - `spanish`: lang "es" gives "Servicios: Médico · Dental…".
  - `file_missing_hides`: `servicesText(null, "X") === null`.
- [ ] **Step 2: Run** `node --test tests/functions/services.test.mjs`. Expected: FAIL (`servicesText` not found).
- [ ] **Step 3: Implement.**
  - Load `services.json` in the same `Promise.all` as pricing. Keep `null` on failure; don't default to `{}`.
  - In `card`, set `.services` text and unhide it, or remove the element when `servicesText` returns `null`.
- [ ] **Step 4: Run all tests:**
  - `node --test tests/functions/*.test.mjs`
  - `python3 -m unittest discover -s tests -t .`

  Expected: all pass.
- [ ] **Step 5: Add a README note** under "Known limits" or a new "Services" section: the source, the organization-wide caveat, and the yearly refresh command. Then commit with the message "Services: show offered services on search cards".
