# Sliding Fee Discount Schedules (SFDS)

Every FQHC must offer a sliding fee discount. Patients at or below 100% of the federal poverty guidelines (FPG)
pay a nominal fee or nothing, and there are discounts up to 200% FPG. **No national dataset of these schedules exists.**
Building one is this project's original contribution.

## What the site does with it

- **Calculator** ("What would I pay?"): household size + income → % of FPG, computed in the browser and kept only in
  the current tab. This works for every center, even without schedule data.
- **Per-center prices**: if a center has a *verified* schedule, each result card shows the headline prices for that
  person's tier, plus the source link and a "confirm with the center" note. Otherwise it shows general guidance.

## Pipeline: nothing is published without a human check

```
discover.py ──► .cache/pricing/candidates + PDFs ──► draft (pricing/drafts/<oid>.json) ──► review.py --approve ──► pricing/data/<oid>.json ──► site
 (crawler)                                            (model or human transcribes)        (a person checks every number)                 (build publishes only these)
```

```bash
python3 scripts/build_data.py --cache                     # once, so .cache/sites.csv exists
python3 scripts/pricing/discover.py --state TN            # find sliding-fee docs for one state
python3 scripts/pricing/validate.py                       # check all drafts + published records
python3 scripts/pricing/review.py                         # list drafts
python3 scripts/pricing/review.py 046560                  # view a draft as a table next to its PDF
python3 scripts/pricing/review.py 046560 --approve --by <github-name>
git add pricing && git commit -m "Verify <org> fee schedule" && git push   # site rebuilds with it
```

## Nationwide sweep and the daily batch (current flow)

`sweep.sh` runs each state through four steps: crawl (`discover.py`), discovery agent (`agent_discover.py`),
two-pass transcription (`transcribe.py`) and **verify** (`verify.py`). It is resumable (`.cache/pricing/sweep/done_<ST>`),
waits out the subscription's usage limit (exit 3, `SWEEP_WAIT`, 30 min) and retries dropped connections soon
(exit 4, `SWEEP_NET_WAIT` 120 s, up to `SWEEP_NET_TRIES` 10 times).

```bash
nohup scripts/pricing/sweep.sh > .cache/pricing/sweep/log.txt 2>&1 &
python3 scripts/pricing/digest.py                          # once a day: what is ready, what was fixed, what waits
python3 scripts/pricing/publish.py --by <you> --dry-run    # then, after reading it, without --dry-run
python3 scripts/pricing/outreach.py --month                # monthly: email drafts for "Contact the center" items
```

**verify.py** runs `autofix.py` on every draft, then one verifier check (Opus, subscription) against the cached
source. Autofix only rounds obvious tier cutoffs (199 -> 200, 149.99 -> 150), blanks cells that break a row's
order, and demotes an "Other" headline that reads "$0" or "100% off". The verifier may only propose four fixes:
`set_unit`, `null_cells`, `demote_primary`, `set_tier_max` (a round-up within 1). It can never change one number
into another; any other fix, or one that doesn't fit the draft, applies nothing and goes to a person.

Verdicts and the owner's standing rules (2026-12-15):

| Verdict | When | What happens |
|---|---|---|
| APPROVE / FIXED | everything matches (after the allowed fixes) | published in the daily batch |
| REJECT | printed end date passed (R1); older than 3 years with no end date (R2); Title X, Ryan White, county program scale (R3) | not published; re-checked next sweep |
| CONTACT | prices but no income ranges, or no service named (R4); nothing clear left after blanking (R5) | `outreach.py` drafts an email |
| SCHEMA_GAP | our format can't hold it, e.g. a separate "No income" level (R6) | collected for a format change |
| NEEDS_HUMAN | none of the rules settles it | a person decides with `review.py` |

R1 and R2 are also enforced in code, whatever the verifier says. A partly clear schedule (R5) is published with the
unclear cells blank ("ask the center") and the reason in the row's `unit`.

Outputs: `pricing/reviews/<ST>-verify.json` (verdicts, reasons, fixes; committed), `.cache/pricing/triage_<ST>/<oid>.md`
(one note per draft) and `pricing/reviews/queue.md` (every open item, grouped: Contact the center / Schema gaps /
Needs human / Rejected). **publish.py** approves only APPROVE/FIXED drafts of unpublished states
(`review_method: "verify"`, `review_verify`), holds back any draft edited after verify, validates, runs both test
suites, commits, pushes and confirms the deploy serves the new record count. A person runs it; nothing
auto-publishes.

## Reviewing a whole state: sample, then bulk (option B, earlier flow)

For a state's sweep results, a person checks a random sample of the **Ready to approve** group (both passes agree,
no rule concerns) against the source documents. If every sampled draft is right, the rest of that group is approved
in one step. Drafts with **Concerns** are always reviewed one by one.

```bash
python3 scripts/pricing/review.py --sample KY             # 1. draw ~10% (at least 2) of the ready drafts
#   → pricing/reviews/KY-sample.json (commit it). Re-running never re-draws; --resample does, and keeps the old draw.
python3 scripts/pricing/review.py --html KY               #    local page: the sample, then every concern draft,
#   → .cache/pricing/review_KY.html                            with source links, local copies and the commands
python3 scripts/pricing/review.py <oid> --approve --by <you>          # 2. each sampled draft, every number checked
python3 scripts/pricing/review.py --reject <oid> --why "..."          #    or take a wrong one out (pricing/rejected/)
python3 scripts/pricing/review.py --approve-ready KY --by <you>       # 3. the rest of the ready group
#   refuses unless every sampled draft is approved and none was rejected, and the report hasn't changed since the draw
#   4. Concerns: review each one with review.py <oid> and --approve or --reject
git add pricing && git commit -m "Verify KY fee schedules (sample-checked)" && git push
```

A record approved this way carries `review_method: "sample"` and `review_sample` (the sample file it relied on);
one approved on its own carries `review_method: "individual"`. If a sampled draft is wrong, the state can't be
bulk-approved: review its ready drafts one by one instead.

## Automated transcription (two passes + checks)

`transcribe.py` turns the PDFs `discover.py` saved into drafts. Two independent passes run on the Claude Code
subscription (`claude -p`, no API key); code then compares them row by row and applies rule checks (poverty-guideline
year and income, effective date, tier bounds, prices that move the wrong way, headline over $100, off-site source,
parts left out). Nothing is published: you still approve with `review.py`.

```bash
python3 scripts/pricing/transcribe.py --state TN          # or --oid 046560; add --fresh to redo saved passes
#   → pricing/drafts/<oid>.json for each schedule, and pricing/reports/<date>-TN.md (+ .json)
python3 scripts/pricing/accuracy.py --report pricing/reports/<date>-TN.json   # PASS/FAIL gate
```

The report has six sections: **Ready to approve** (both passes agree, no rule concerns), **Concerns** (each with
the row, both values and a plain-English reason), **Unchanged** (already published, same numbers), **No document**
(needs the discovery agent, a phone call, or the FOIA records), **Not a price schedule** (both passes found only a
form or policy; the center goes back to the discovery agent), and **Errors**.
If the subscription's usage limit is reached the run stops with exit code 3 and keeps finished passes
(in `.cache/pricing/runs/`): run the same command again after the reset.

## Discovery agent (stage 2)

For centers where the crawler found nothing (or only forms and policies), `agent_discover.py` runs one Claude search
session per center (Sonnet, subscription). The agent can only search and read the web; it answers with URLs. The
script then downloads them itself, politely, and only from the center's HRSA-listed site, a site that one redirects to,
HRSA, or a file host that the center's own page links to. Error pages and tiny files are refused; WebP images and
old Word files are converted. Accepted files are added to the candidates, so `transcribe.py` picks them up.

```bash
python3 scripts/pricing/agent_discover.py --state KY      # or --oid 044090; --fresh redoes centers already searched
#   → .cache/pricing/discovery/<oid>.json and pricing/reports/<date>-KY-discovery.md
python3 scripts/pricing/transcribe.py --state KY          # drafts from what it found
```

Each center gets an outcome: **found**, **no_website**, **blocked** (the site refuses automated visits; we never
work around that automatically: open it in a browser yourself if you want it), **nothing_posted**, **policy_only**
(a policy or form without prices), **not_found**, or **error**. If the agent says the center moved to a new site
but the old one doesn't redirect there, the report shows it as "not verified" and nothing is downloaded from it;
add the site by hand if it is right. Usage limit: exit 3, rerun the same command.

Tests: `python3 -m unittest discover -s tests -t .`

## Record format

`schema.json` is the reference. A record is shaped like the table in the document: **tiers are the columns,
fees are the rows**. Each row has one amount per tier, so a reviewer can check it line by line.

- `tiers`: `[{max_fpg: 100, label: "Nominal"}, {max_fpg: 138}, …]`. Above the last tier means full charge.
- `fees`: `[{service, item, primary, type, amounts: [..one per tier..], unit, note}]`
  - `type`: `flat` ($), `percent_discount` (% off full charge), or `cost_plus` (cost + $, common for pharmacy)
  - `types` (optional): one type per tier, for a row that changes type across income levels, e.g. a $30
    nominal fee at the lowest tier and % off at the others: `"types": ["flat", "percent_discount", …]`.
    `type` is then the most common type among the tiers with an amount, so readers that only know `type` keep working.
    Use one row with `types`, not two half-empty rows or a flat amount in `note`.
  - `primary: true` marks the one row per service shown as the headline price on the site
- `oid` is the HRSA BHCMIS Organization ID (6–8 characters). Schedules belong to the organization, not the site.
- Provenance: `source_kind` (`center_site`, `hrsa_foia`, `submission`), `source_sha256` (to detect changes),
  `found_on` (the center's page linking to an off-site file). `verified_by` is a GitHub username or `employee:<domain>`.

## Pilot results (Tennessee, Dec 2026)

30 organizations → 2 machine-readable schedules found and drafted, 7 more with a sliding-fee page but no PDF,
21 with nothing found automatically (no website listed, the site blocks bots, or the menus are built with JavaScript).
**Expect automated discovery to find roughly 1 in 4.** The rest will need a person to look, a phone call, or the
center to submit its own schedule.

## Guardrails

- Drafts never reach the site. The build refuses to run if any published record fails validation.
- Always show the source link and the schedule year. Always say "confirm with the center".
- Records older than ~15 months are flagged "may be out of date". The FPG changes every January.
- Never imply someone will be turned away. FQHCs must serve everyone regardless of ability to pay.
- The crawler honors robots.txt, waits between requests, and identifies itself.
