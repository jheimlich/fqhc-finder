# Usage counts: where people search, and that they need this

Date: 2026-12-09 · Status: draft for owner approval

## Why

The owner wants two things from analytics:
1. **Find addressable gaps:** places where people search and find few or no health centers, or centers without prices. That tells us where discovery work, outreach or advocacy matters most.
2. **Show the need:** a headline number ("12,400 searches, 3,100 calls to health centers this year") for funders, partners and the public.

## Goals, non-goals, anti-goals

- **Goals:** counts by area and by day; a gap table; a headline total; free to run; works on the current static site.
- **Non-goals:** per-person journeys, funnels, A/B tests, real-time dashboards.
- **Anti-goals:** anything that could identify a visitor or expose what they typed. No cookies, no IP addresses, no incomes, no full ZIP codes, no third-party scripts. The privacy note on the site must stay true.

## Approach (owner picked option 2)

Considered:
1. Cloudflare Web Analytics + Google Search Console only. Free and no code, but it can't see searches inside the site, so there's no gap map.
2. **(Picked)** Option 1 plus our own anonymous counters: a Cloudflare Pages Function that adds 1 to a counter in a D1 database (Cloudflare's free SQL store).
3. A paid service (Plausible, ~$9/mo). Nicer dashboards, but the data sits with another company, for what option 2 does for free.

## Design

**What the page sends.** `app.js` sends one small `POST /api/count` (with `navigator.sendBeacon`, so it never slows the page) for:

| Event | Fields sent |
|---|---|
| `search` | `zip3`: first 3 digits of the ZIP searched, or of the nearest ZIP for a city search; `found`: bucket of centers within 25 miles (`0`, `1-2`, `3-9`, `10+`); `priced`: bucket of those with a fee schedule (`0`, `1+`) |
| `call` / `directions` / `website` | `state` of the center clicked |
| `calculator` | `state` of the search; no household size or income |
| `view` | `lang` (`en` or `es`) |

**What the server keeps.** The function checks each field against a fixed list (unknown values are dropped), then does one `INSERT … ON CONFLICT DO UPDATE SET n = n + 1` into a single table `counts(day, event, zip3, state, found, priced, lang, n)`. Raw requests are never stored. IP and user agent are not read. The day is UTC.

**Gap view.** A small script, `scripts/usage_report.py`, queries D1 through `wrangler d1 execute` and writes a Markdown report:
- searches by state and ZIP3;
- the share of those searches with `found = 0` or `priced = 0`, ranked;
- calls and directions clicks;
- totals for the headline.

It runs by hand; no dashboard.

**Also turned on:** Cloudflare Web Analytics (page views, countries, referrers; cookieless) and Google Search Console (search queries that bring people in; DNS-verified, no script). Both need the owner's Cloudflare and Google accounts. Turn them on once the custom domain is live, so the history starts there.

**Privacy note** on the site, one line, in English and Spanish: "We count searches by area (first 3 digits of the ZIP) to see where people need care. We never store your income, your exact location, or anything that identifies you."

## Constraints

- Free tiers: D1 allows 100k writes/day and Pages Functions 100k requests/day. Counting stays far below that. If the function fails or the limit is hit, the site keeps working; the count is lost silently.
- Bots: only real browsers running JS send events. That's good enough for trends; no bot filtering beyond that.
- `app.js` stays framework-free; the function is plain JS; no new dependencies.

## Left to the builder

- Exact bucket boundaries, the table's indexes, and how the city search picks a ZIP3.
- Wiring the D1 binding (a `wrangler.toml` with `pages_build_output_dir = "public"`, or the dashboard).

**Needs the owner, once:** run `wrangler login`, or create the D1 database in the dashboard. Creating a resource in their Cloudflare account is theirs to approve; approving this design counts as that approval.
