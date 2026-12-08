# Phase 2: Sliding Fee Discount Schedules (SFDS)

## The opportunity

Every FQHC is required to have a sliding fee discount schedule (SFDS). Patients at or below 100% of the
federal poverty guidelines (FPG) pay nothing or a nominal fee, and there are discounts up to 200% FPG.
**There is no national dataset of these schedules.** Each center publishes its own PDF, or doesn't publish one.
Collecting them is the original contribution this project can make.

## What users get

1. A **"What would I pay?"** calculator: enter household size + yearly income, get your % of FPG (computed in the browser, never sent anywhere).
2. On each result card, the center's tier for you, e.g. *"Medical visit: $20 · Dental: $35 · 2026 schedule · source PDF"*.
3. Centers without data show *"Ask about the sliding fee scale"*, plus a link to submit a schedule.

## Data model

Schedules belong to the **organization** (`oid` = BHCMIS Organization ID in the HRSA file), not to each site.
One file per org: `pricing/data/<oid>.json`, validated against a JSON Schema (to be written in Phase 2).

```json
// ILLUSTRATIVE ONLY: dollar amounts are made up
{
  "oid": "044110",
  "organization": "United Neighborhood Health Services, Inc.",
  "effective": "2026-03-01",
  "fpg_year": 2026,
  "source_url": "https://example.org/sliding-fee-2026.pdf",
  "retrieved": "2026-12-08",
  "verified_by": "github-username",
  "tiers": [
    { "max_fpg": 100, "medical": { "type": "flat", "amount": 20 }, "dental": { "type": "flat", "amount": 30 } },
    { "max_fpg": 150, "medical": { "type": "flat", "amount": 35 }, "dental": { "type": "percent_discount", "amount": 60 } },
    { "max_fpg": 200, "medical": { "type": "flat", "amount": 50 }, "dental": { "type": "percent_discount", "amount": 40 } }
  ],
  "notes": "Proof of income required; nominal fee waived for homeless patients."
}
```

## How to collect it (cheapest first)

1. **Crawl:** for each org website in the HRSA file (~1,500 orgs), fetch the homepage plus a few likely paths and
   look for links that match `sliding|fee|discount|escala`. Save candidate PDFs and pages.
2. **Extract:** have an LLM read each candidate into the JSON above, with `source_url` and page number.
3. **Human review (required):** a volunteer compares the JSON with the PDF before it is published.
   Pricing shown to vulnerable patients must never be unverified model output.
4. **Crowdsource:** a "Submit a schedule" form or a GitHub PR template. Centers can submit their own schedules too.
5. **Freshness:** the FPG changes every January and schedules get updated. Flag any record older than 15 months as stale.

## Guardrails

- Always show the source document link and its date. Always say "confirm with the center".
- Never imply someone will be turned away. FQHCs must serve everyone regardless of ability to pay.
