# Usage Counts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Count searches, clicks and calculator use anonymously by area and day, so the owner can see coverage gaps and show the need.

**Architecture:** `app.js` sends a tiny JSON event with `navigator.sendBeacon` to a Cloudflare Pages Function, `functions/api/count.js`. The function validates every field against fixed lists, buckets the numbers itself, and adds 1 to a daily counter row in D1. `scripts/usage_report.py` queries D1 through `npx wrangler@4 d1 execute --remote --json` and writes a Markdown gap report.

**Tech Stack:** Cloudflare Pages Functions (plain ES modules), D1 (SQLite), Node 22 `node:test` for the function's tests, Python 3 stdlib + unittest for the report.

**Spec:** `docs/superpowers/specs/2026-12-09-usage-counts-design.md`

## Global Constraints

- Never stored or read: cookies, IP addresses, user agents, incomes, household sizes, full ZIP codes, raw requests. Only daily counters.
- Events and fields (spec table): `search` (zip3, state, found, priced), `call` / `directions` / `website` (state), `calculator` (state), `view` (lang). Buckets: found `0`, `1-2`, `3-9`, `10+` (plus `no_place` when the place can't be found); priced `0`, `1+`.
- The site keeps working if counting fails; the function always answers `204` and never throws to the page.
- No new runtime dependencies; `app.js` stays framework-free; wrangler is used only by hand (`npx wrangler@4`).
- Privacy note, verbatim: EN "We count searches by area (first 3 digits of the ZIP) to see where people need care. We never store your income, your exact location, or anything that identifies you." ES "Contamos las búsquedas por zona (los 3 primeros dígitos del código postal) para saber dónde se necesita atención. Nunca guardamos sus ingresos, su ubicación exacta ni nada que lo identifique."
- Tests: `python3 -m unittest discover -s tests -t .` and `node --test tests/functions/*.test.mjs`.

## Rulings made while planning

- **The server buckets, not the browser.** The page sends the raw count of centers found and priced; the function turns them into buckets. That keeps the logic in one tested place. The counts themselves say nothing about the visitor.
- **City and "near me" searches send `state`, not `zip3`.** The spec said "nearest ZIP for a city search", but the site has no city-to-ZIP table, and looking one up costs a download per search. The city label ends in the state ("Hazard, KY"); for "near me" the state comes from the nearest result. `zip3` is sent only when a ZIP was typed. Cost if wrong: gaps for city searches show by state, not by ZIP3.
- **Empty string, not NULL, for absent fields.** SQLite treats NULLs in a unique key as distinct, so `ON CONFLICT` would never fire and every event would add a new row.

## Review Focus

1. A garbage, oversized or hostile body (huge JSON, an unknown event, `zip3: "12345"`, `state: "<script>"`, `found: -1`, `found: "lots"`) must be dropped or cleaned to `''`, never stored as given, and never cause a 500.
2. A D1 error (database missing, binding absent locally) must still return 204.
3. A request from another site (`Origin` set and not our host) must not be counted.
4. Absent fields must be stored as `''` so repeated identical events add to one row (n goes 1 → 2), not new rows.
5. `tel:` clicks must still be counted, even though the page is navigating away (that's why it uses sendBeacon).

---

### Task 1: The counter function

**Files:**
- Create: `functions/api/count.js`, `migrations/0001_counts.sql`, `wrangler.toml`
- Test: `tests/functions/count.test.mjs`

**Interfaces:**
- Produces:
  - `export function clean(body: object, today: string) -> {day, event, zip3, state, found, priced, lang} | null`, with every field a string (`''` when absent or invalid). Returns null for an unknown event or a non-object body.
  - `export async function onRequestPost({request, env})`: always returns `new Response(null, {status: 204})`.
  - Table `counts(day TEXT, event TEXT, zip3 TEXT, state TEXT, found TEXT, priced TEXT, lang TEXT, n INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(day, event, zip3, state, found, priced, lang))`.
  - `wrangler.toml`: `name = "fqhc-finder"`, `pages_build_output_dir = "public"`, `compatibility_date = "2026-12-01"`, `[[d1_databases]] binding = "DB"`, `database_name = "fqhc-counts"`, `database_id = "REPLACE_IN_TASK_4"`.

- [ ] **Step 1: Failing tests** in `tests/functions/count.test.mjs` (`node:test` + `node:assert/strict`; fake `env.DB` records `prepare(sql).bind(...args).run()` calls):
  - `clean_search_buckets`: `clean({e:"search", zip3:"418", found:0, priced:0}, "2026-12-09")` → `{day:"2026-12-09", event:"search", zip3:"418", state:"", found:"0", priced:"0", lang:""}`. Counts 1 → `"1-2"`, 3 → `"3-9"`, 12 → `"10+"`, priced 2 → `"1+"`, `found:"no_place"` → `"no_place"`.
  - `clean_rejects_bad_values`: `zip3:"12345"`, `zip3:"4a8"`, `state:"<script>"`, `state:"ZZ"`, `found:-1`, `found:"lots"`, `lang:"fr"` each come out as `''`. `state:"ky"` → `"KY"`. Unknown event `"hack"` → null. `clean("x")` and `clean(null)` → null.
  - `clean_drops_fields_not_for_event`: `{e:"call", state:"TN", zip3:"372", lang:"es"}` → zip3 `''`, lang `''`, state `"TN"`. `{e:"view", lang:"es", state:"TN"}` → state `''`.
  - `post_upserts_one_row`: valid body → exactly one `run()`, SQL contains `ON CONFLICT` and `n = n + 1`, bound values match `clean(...)`; status 204.
  - `post_ignores_garbage_and_errors`: invalid JSON → 204 and no `run()`; body over 1024 bytes → 204 and no `run()`; `env.DB` whose `run()` throws → 204; `env` with no `DB` → 204.
  - `post_ignores_other_sites`: `Origin: https://evil.example` → 204 and no `run()`; same-host Origin or no Origin → counted.
- [ ] **Step 2:** Run `node --test tests/functions/*.test.mjs` → FAIL (module not found).
- [ ] **Step 3:** Implement `functions/api/count.js`. The state list is the 50 states + DC + PR, GU, VI, AS, MP, FM, MH, PW. Read the body with `request.text()` and check its length before parsing. Day = `new Date().toISOString().slice(0, 10)`. Then write `migrations/0001_counts.sql` and `wrangler.toml` as in Interfaces.
- [ ] **Step 4:** Run `node --test tests/functions/*.test.mjs` → PASS; Python suite still OK.
- [ ] **Step 5:** Commit `Usage counts: anonymous counter function and D1 schema`.

### Task 2: The page sends events, and says so

**Files:**
- Modify: `public/app.js` (STRINGS en/es, `run()` / `searchText()` / `card()` / calculator submit / `init()`, header comment), `public/index.html` (footer)

**Interfaces:**
- Consumes: Task 1's body shape `{e, zip3?, state?, found?, priced?, lang?}`.
- Produces: `function countEvent(e: string, fields: object): void` in `app.js`. It calls `navigator.sendBeacon("/api/count", new Blob([JSON.stringify({e, ...fields})], {type: "application/json"}))` inside try/catch, and does nothing if `sendBeacon` is missing.

- [ ] **Step 1:** Add `countEvent` and the calls:
  - **`view`:** once in `init()`, with `{lang}`.
  - **`search`:** only for a new search from `searchText` or "near me". Not for radius or school-filter changes. Pass a `{counted: false}` flag into `run`. Fields:
    - `zip3`: the first 3 digits when the query starts with 5 digits;
    - `state`: from the city label (`/,\s*([A-Z]{2})$/`), else the nearest result's `s.s`;
    - `found`: `state.results.length`;
    - `priced`: the number of results with `pricing[s.oid]`.
  - **Place not found:** `searchText` sends `search` with `{found: "no_place", zip3}`.
  - **`call` / `directions` / `website`:** a `click` listener on each card link, with `{state: s.s}`.
  - **`calculator`:** on a valid calculator submit, with `{state: state.all?.[0]?.s ?? ""}`. Never send household size or income.
- [ ] **Step 2:** Add the privacy note:
  - a new string key `counting` with the exact EN/ES copy from Global Constraints;
  - a footer `<p data-i18n="counting">` in `index.html`;
  - header comment changed to "no framework, no build step, no tracking (anonymous counts only, see functions/api/count.js)";
  - `calcHelp` kept: income still never leaves the device.
- [ ] **Step 3:** Run `node --check public/app.js` → no output. Run `grep -n countEvent public/app.js` and read each call: none passes `household`, `income`, `#hh` or `#income`.
- [ ] **Step 4:** Commit `Usage counts: the page sends anonymous events; privacy note`.

### Task 3: The gap report (`scripts/usage_report.py`)

**Files:**
- Create: `scripts/usage_report.py`
- Test: `tests/test_usage_report.py`

**Interfaces:**
- Produces:
  - `QUERIES: dict[str, str]`, with keys `by_state`, `gaps_zip3`, `clicks_by_state`, `totals`. Each SQL takes the start day as a literal; days are validated `YYYY-MM-DD` before formatting.
  - `def query(sql: str, runner=subprocess.run) -> list[dict]`: runs `npx wrangler@4 d1 execute fqhc-counts --remote --json --command <sql>` and returns `json[0]["results"]`. Raises `SystemExit` with a readable message if wrangler fails, e.g. "run `npx wrangler@4 login` first".
  - `def build_report(data: dict[str, list[dict]], since: str, today: str) -> str`.
  - `def main(argv=None) -> int`: `--since YYYY-MM-DD` (default: 30 days ago); writes `.cache/usage/<today>.md` (kept out of git) and prints the path.

- [ ] **Step 1: Failing tests:**
  - `test_report_ranks_gaps`: rows for zip3 418 (20 searches, 15 with found 0) and 372 (50 searches, 0 with found 0). 418 is listed first under "Searches that found no center", with "15 of 20 (75%)". 372 is not listed.
  - `test_report_totals_headline`: the totals rows give a line containing "searches" and "calls" with thousands separators (`12,400`).
  - `test_report_empty`: empty data gives "No counts yet", with no crash.
  - `test_query_builds_wrangler_command_and_parses`: a fake runner checks argv contains `d1`, `execute`, `fqhc-counts`, `--remote`, `--json`, and returns stdout `[{"results":[{"a":1}]}]` → `[{"a":1}]`.
  - `test_query_failure_is_readable`: the runner returns exit code 1 → `SystemExit`, with a message that mentions `wrangler@4 login`.
  - `test_since_must_be_a_date`: `main(["--since", "1; DROP TABLE counts"])` → `SystemExit`.
- [ ] **Step 2:** Run `python3 -m unittest tests.test_usage_report` → FAIL.
- [ ] **Step 3:** Implement. The report sections are:
  - Headline totals;
  - Searches by state (searches, % found none, % no prices);
  - Searches that found no center (by ZIP3, top 25, plus state rows where zip3 is `''`);
  - Searches with no prices nearby (top 25);
  - Calls / directions / website clicks by state.
- [ ] **Step 4:** Run → PASS; full Python suite OK.
- [ ] **Step 5:** Commit `Usage counts: gap report`.

### Task 4: Set up D1, check end to end, document

**Files:**
- Modify: `wrangler.toml` (real `database_id`), `README.md` (a "Usage counts" section: what is counted, how to run the report)

- [ ] **Step 1:** The owner runs `! npx wrangler@4 login` once. Expected: `npx wrangler@4 whoami` shows their account.
- [ ] **Step 2:** Run `npx wrangler@4 d1 create fqhc-counts`, then put the printed `database_id` into `wrangler.toml`. Then run `npx wrangler@4 d1 migrations apply fqhc-counts --remote`. Expected: the `counts` table exists (`d1 execute … --command "SELECT name FROM sqlite_master"`).
- [ ] **Step 3: Local check.**
  - Run `npx wrangler@4 d1 migrations apply fqhc-counts --local` and `npx wrangler@4 pages dev public` in the background.
  - POST a search body with curl. Expected: 204.
  - Run `d1 execute fqhc-counts --local --command "SELECT * FROM counts"`. Expected: one row with n=1; posting again gives n=2.
  - In a browser, search ZIP 37203. Expected: a `search` row for 372, and the page works with no console errors.
- [ ] **Step 4:** README section; commit `Usage counts: D1 setup and README`; push to main (the owner approved this design). After the deploy, curl-POST the live `/api/count` (Expected 204), then query `--remote`. Expected: the row is there. Delete the test row with a `DELETE … WHERE day=… AND zip3='000'`. Test bodies use zip3 `000` so they're easy to remove.
- [ ] **Step 5:** Run `python3 scripts/usage_report.py`. Expected: a report written with no errors.
