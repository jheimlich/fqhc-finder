# Patient site: UI, pricing display, and SEO proposal

> **Status: on hold (owner, 2026-12-08).** Proposal only; nothing here is built yet.

Date: 2026-12-08 · Status: proposal (not approved) · Scope: `public/`, `scripts/build_data.py`

Based on the code at `802d2ea` and the live site. Numbers come from the current `public/data`:
18,151 sites, 1,529 organizations, 5,421 cities, 59 states/territories, 1,755 deployed files, 2 verified schedules.

## 1. Current UI

**What works.** It is fast: about 8 KB of gzipped JS, no framework, no web fonts, and it loads only the nearby
grid cells. ZIP and city lookup happen on the device. Each card puts **Call** first, as a `tel:` link. There is a
skip link, focus moves to the results, reduced motion is respected, and school-only sites are hidden by default.
Calculator answers stay in `sessionStorage`. The copy is plain, and "No one is turned away" is stated.

**What gets in the way**

- **Most people never see a price.** The price box only appears after someone opens the collapsed
  "What would I pay? (optional)" panel above the results and fills it in. When they submit, the cards
  re-render off-screen and nothing is announced.
- **The worst case is on the card.** Above 200% FPG a card says "Doctor visit: full charge" and nothing else.
  The reassurance ("you can't be turned away") appears only in the calculator, not next to the price.
- **The reassurance is below the fold.** "No one is turned away" sits under the results.
- **Dead ends.** "No health centers within 25 miles" leaves the person with nothing to do next.
- **Jargon.** "FQHC Look-Alike", "Shared location", "40 hrs/week" (which reads like opening hours).
- **Accessibility.** The accent `#d9622b` on the card background is about 3.6:1. That fails WCAG AA for the
  small bold distance line and for the % figure. `aria-label="View"` is never translated. Map popups have no
  directions link.
- **Spanish** is a client-side toggle with no URL, so it can't be shared or indexed. The HTML ships in English,
  so Spanish users see English first, and "FQHC Look-Alike" is never translated. The Spanish copy should get
  one review by a native speaker.
- **Privacy leak.** Opening the map loads Leaflet from unpkg.com and tiles from OSM, which are third-party
  requests.
- **SEO basics are missing.** Without JS the page is an empty shell. Every unknown path, including
  `/robots.txt` and `/sitemap.xml`, returns the home page with HTTP 200 (a "soft 404"). There is no canonical
  link, no Open Graph tags, and no structured data.

## 2. Showing prices as coverage grows

**Rules.** Sort nearest first, always. Never sort or filter by price: a missing schedule doesn't mean a center
is expensive. Every price shows its source link, the schedule year, and "Confirm with the center."

**Show a signal before the calculator.** For any center with a schedule, the card shows a range from its tiers,
which is honest without knowing the person's income:

```
┌──────────────────────────────────────────────┐
│ 1.2 MI AWAY                                  │
│ Lifespan Health – Main St                    │
│ 120 Main St, Nashville, TN 37203             │
│ ┃ Sliding fee: doctor visit $25–$50          │
│ ┃ See your price → (opens calculator)        │
│ [ Call (615) 555-0100 ] [Directions] [Web]   │
└──────────────────────────────────────────────┘
```

Once household and income are entered, the card shows that person's price. The fine print changes with the
record's state. `build_data.py` already has the fields for this; it needs to add `source_kind` and
`stale_reason`:

| State | Headline | Fine print |
|---|---|---|
| Verified, from the center's site or a verified employee | **Your price here:** Doctor visit $25 · Dental $35 | From Lifespan Health's 2026 fee schedule · [source] · Confirm with the center. |
| Verified, stale (effective date >15 months old, or behind the current FPG year after Feb 15, per the approved spec) | **About** $25 · Dental **about** $35 | ⚠ These prices are from 2024 and may be out of date. · [source] · Confirm with the center. |
| From HRSA records (`hrsa_foia`) | same as above | From HRSA records (2024 schedule) · may be out of date (if flagged) · [source PDF] · Confirm with the center. |
| No schedule | You likely qualify for a discount (your income is about 140% of the poverty guideline). | We don't have this center's price list yet. When you call, ask about the "sliding fee scale." |
| Above the last tier (any state) | Full price at your income. | **You can't be turned away.** Ask about payment plans. |

Write "these prices are from 2024" rather than only "may be out of date": a year means something to readers who
skim. Use the amber border only for stale prices. Teal means current. Don't use red.

The "no one is turned away" claim rests on Health Center Program requirements (Section 330 of the Public
Health Service Act; HRSA Health Center Program Compliance Manual, ch. 9 "Sliding Fee Discount Program" and
ch. 16 "Billing and Collections"). Quote it from there; don't paraphrase further.

**Results header.** Under the count, add one line: "Every center here must see you, even if you can't pay."
If no household info has been entered, also show "Add your household size and income to see prices"; this
opens the calculator inline. After the calculator is submitted, announce "Prices updated for a household of 3"
through the existing `#status` live region.

**Footer coverage line**, taken from `meta.json`: "We have price lists for 412 of 1,529 health centers."

**Payload.** `pricing.json` is fetched whole on every visit. At ~1,500 records it would be a few MB. Before
coverage passes ~100 organizations, move a slim copy into each `cells/<key>.json` file
(`{"sites":[…],"pricing":{oid:{tiers, primary rows, year, effective, kind, stale, source}}}`). Full tables
belong on the center pages (§4).

## 3. "Is this out of date?" entry point

The patient's view stays quiet. On a card, it appears only as the last item in the price fine print:

```
From Lifespan Health's 2026 fee schedule · source · Confirm with the center.
Price wrong? Send the current schedule
```

On the center page (§4), it gets a small section at the bottom:

```
── For health center staff ──────────────────────
Work at Lifespan Health? Send your current sliding fee
schedule. If you use a @lifespanhealth.com email, it can be
published after an automatic check. Others are reviewed first.
[ Send the current schedule ]
```

Both links go to `/update/?org=046560` (and `/es/update/…`), a separate page that holds the form. Turnstile and
the Pages Function load only on that page, so patient pages stay script-free apart from `app.js`. The form says
what happens next ("We review every submission. Patients see a change only after it's checked") and that the
email is used only to confirm, then deleted (per the approved spec, §6).

## 4. SEO and discoverability

**Approach.** Generate static, crawlable pages at build time from the same data. Add a `render_pages()` step to
`build_data.py`, using only the standard library (`html.escape`, f-string templates). Pages work without JS;
`app.js` enhances them (calculator, "search near here").

| Output | Count (EN + ES) | Typical size |
|---|---|---|
| `/` and `/es/`: home page with real HTML, plus a "Browse by state" list | 2 | 8 KB |
| `/<st>/`: cities with site counts, organizations | 59 × 2 = 118 | 10–30 KB |
| `/<st>/<city>/`: every site (address, `tel:`, directions, org link, price range), "nearby in other towns" (10 nearest), "Search near here" | 5,421 × 2 = 10,842 | median ~8 KB (~3 KB gzipped); cap at 60 sites, with a link to the app (LA has 293) |
| `/center/<oid>-<slug>/`: all sites by city, the full fee table (tiers × primary rows), source/year/confirm, staff update link | 1,529 × 2 = 3,058 | median ~15 KB, largest ~120 KB |
| `/update/`, `/404.html`, `/robots.txt`, `/sitemap.xml` (index → `sitemap-en.xml`, `sitemap-es.xml`) | ~6 | — |

That is about 14,000 new files, plus 1,755 existing, so ~15,800 in total, which is close to Cloudflare Pages'
per-deployment file limit (20,000 on the free plan per Cloudflare's docs; verify before building). Free about
800 files by sharding ZIPs by 2 digits instead of 3 (~100 shards of ~8 KB). Each sitemap holds ~7,000 URLs,
well under the protocol's 50,000. Leave out `lastmod` rather than stamping the nightly build date on every page.
A failing city page must not block the build; the existing HRSA row-count guard stays.

**On every page:**

- **Title and meta.** For example: "Low-cost health centers in Nashville, TN (12) · Community Health Finder" /
  "Centros de salud de bajo costo en Nashville, TN (12)". Description: "12 community health centers in
  Nashville. Care for everyone, with or without insurance. Fees based on income. Addresses, phones, prices."
- `<link rel=canonical>`, reciprocal `hreflang` en / es / x-default, and Open Graph title/description.
- **JSON-LD.** One `MedicalClinic` per site: name, `PostalAddress`, `geo`, telephone, `url`, and
  `parentOrganization` (`MedicalOrganization`), plus a `BreadcrumbList`. **Don't put prices in structured
  data**: search snippets would show them without the year, source, and "confirm" caveats. No ratings.
- **Language comes from the URL.** The toggle links to the matching page in the other language. Replace the
  `navigator.language` auto-switch with a one-line "Ver en español" suggestion. Move `STRINGS` into
  `public/i18n.json` so Python and JS share one source.
- **`_headers`.** Cache `/data/*` for a day. Add a CSP with `default-src 'self'` plus the tile host, which also
  documents the no-tracking stance. Self-host Leaflet.
- **Measurement without tracking.** Use Google Search Console with DNS verification. It adds no script, cookie,
  or beacon to the site. Don't use Cloudflare Web Analytics, because it injects a beacon.
- **Print stylesheet** for center pages, so clinics, 211 lines, and promotoras can hand them out.

## 5. Priorities (impact ÷ effort)

1. **Put the full-charge reassurance on the card, and show the $X–$Y price range before the calculator.**
   About 20 lines of JS and copy. It removes the most likely "too expensive, I won't go" moment and makes the
   pricing work visible.
2. **Add `robots.txt`, `404.html`, a canonical link, and OG tags.** Ten minutes of work, and it stops every
   URL from being a soft 404 before any pages are generated.
3. **Bring the calculator into the results flow.** Add the prompt line in the results header and announce
   updates. Today the feature is effectively hidden.
4. **Add `source_kind` and `stale_reason` to the build output, and use the state table copy.** This must ship
   before the FOIA records land, or ~1,000 old schedules will look current.
5. **Generate state, city, and center pages with a sitemap, JSON-LD, and `/es/`.** This is the biggest
   discoverability win. It is moderate work, but it is stdlib only and uses data the build already has.
6. **Fix accessibility and Spanish leftovers, and self-host Leaflet.** Darken the accent to ≥4.5:1, translate
   the remaining labels, and stop third-party requests. Each of these is small.
7. **Shard pricing into the cell files.** Do this before ~100 schedules, so first load stays small as coverage
   grows.
8. **Add the "Price wrong? Send the current schedule" link and the `/update/` page.** It's cheap to add the
   link now, but it can wait for submissions (phase 5).
