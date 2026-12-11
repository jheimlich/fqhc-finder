# Services offered, from UDS (design, approved 2026-12-10)

## Why
Patients need to know whether a center offers the care they need (dental, mental health, and so on)
before they travel there. HRSA publishes this per organization in the yearly UDS workbooks.

## Goals / non-goals / anti-goals
- Goal: show the kinds of care each organization offers, on center pages, city pages and search
  cards, in English and Spanish.
- Non-goals for now: a services search filter (wait for a full dataset), per-location services, and
  telehealth.
- Anti-goals: hiding a center, or implying "no dental" when we simply don't know. Withheld or missing
  data reads "not reported, call to ask" (same principle as `ambiguous-price-ask-center`).

## Constraints
- About 42% of awardees withhold Table 5 (2022: 579 of 1,370 show `---`).
- Data is organization-wide, not per site.
- The nightly Cloudflare build is Python stdlib only and should not download the 29 MB workbook.
- The free plan's file limit: services ship as one JSON file, not one per center.

## Approaches
1. **Shown only (chosen):** a services line plus a caveat; nothing is filtered.
2. Search filter: rejected for now, because it would hide the roughly 42% of centers that didn't report.

## Design
- `scripts/services/extract_uds.py` (run yearly, locally; openpyxl allowed) reads `H80-YYYY.xlsx`
  and `LAL-YYYY.xlsx` (Table5) and writes `services/uds.json`:
  `{"year": 2025, "orgs": {"<BHCMIS id>": ["medical","dental",...] | null}}`.
  `null` means the center withheld the table.
- A service is offered when its "Patients (c)" total is > 0. This covers medical (T5 line 15),
  dental (19), mental health (20), substance use (21) and vision (22d). Pharmacy is offered when the
  pharmacy personnel FTE (line 23) is > 0, i.e. on-site staff. The extractor finds columns by the
  label row text, not by fixed position, so a layout change fails loudly.
- `build_data.py` copies the orgs that are in the site file to `public/data/services.json`.
- `build_pages.py` (cards, center page) and `public/app.js` (search cards) render:
  - EN: "Services: Medical · Dental · … — offered somewhere in this organization; call to ask which
    locations. (Center's 2025 report to HRSA)"
  - ES: equivalent.
  - When `null` or missing: "Services: not reported — call to ask".
- Yearly refresh noted in the README.

## Left to the builder
Exact wording and styling, the Spanish copy, and the shape of the tests.

## Rulings after review (2026-12-11)
- `--` in UDS means 1–15 patients (suppressed small count), so the service counts as offered. Only `---`
  means withheld. Any other non-numeric marker stops the extractor.
- Mental health and substance use also count patients seen by primary care and other staff (Table 5
  addendum lines 20a01–04 and 21a–h). Line 21 alone missed addiction care given in primary care at 388
  organizations, which would have implied those centers don't offer it.
- Names: "Substance use treatment" and "On-site pharmacy" (contract pharmacies aren't counted); Spanish
  "Atención médica".
