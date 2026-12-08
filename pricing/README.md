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

## Record format

`schema.json` is the reference. A record is shaped like the table in the document: **tiers are the columns,
fees are the rows**. Each row has one amount per tier, so a reviewer can check it line by line.

- `tiers`: `[{max_fpg: 100, label: "Nominal"}, {max_fpg: 138}, …]`. Above the last tier means full charge.
- `fees`: `[{service, item, primary, type, amounts: [..one per tier..], unit, note}]`
  - `type`: `flat` ($), `percent_discount` (% off full charge), or `cost_plus` (cost + $, common for pharmacy)
  - `primary: true` marks the one row per service shown as the headline price on the site
- `oid` is the HRSA BHCMIS Organization ID (6–8 characters). Schedules belong to the organization, not the site.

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
