# Community Health Finder

A free, fast, accessible way to find a Federally Qualified Health Center (FQHC) near you,
in English and Spanish. It has no accounts, no tracking, no API keys, and no server.

## Architecture

```
 HRSA daily CSV ─┐                         ┌─ public/data/cells/<lat>_<lon>.json  (sites in 1° grid cells)
 (18k sites)     ├─► scripts/build_data.py ┼─ public/data/zips/<3-digit>.json     (ZIP → lat/lon)
 Census ZIP      ┘    (Python stdlib)      ├─ public/data/cities.json             ("City, ST" → lat/lon)
 centroids                                 └─ public/data/meta.json
                                                     │
   push to main, or nightly GitHub Action ──► Cloudflare Pages build (scripts/cf_build.sh)
     (pings a deploy hook)                           │  static hosting, free
                                                     │
                     Browser: index.html + app.js ◄──┘
                       • looks up the ZIP or city locally (no geocoding API)
                       • loads only the 1–9 grid cells near the user (~20–150 KB)
                       • sorts by distance, then shows the list (map is optional and lazy-loaded)
```

**Why static?** The data changes about once a day and is public. A static site is free to host,
survives traffic spikes, stays fast on a slow phone, and has no server to patch or pay for.

## Run locally

```bash
python3 scripts/build_data.py        # downloads HRSA + Census data (~15 MB) into public/data
cd public && python3 -m http.server 8765
# open http://localhost:8765/?q=37203
```

## Deploy (free)

Hosted on **Cloudflare Pages** (free, unlimited bandwidth, works with a private repo).

1. Cloudflare dashboard → **Workers & Pages → Create → Pages → Connect to Git** → pick `fqhc-finder`.
2. Build settings: Framework preset **None** · Build command `bash scripts/cf_build.sh` · Output directory `public`.
3. Deploy. Every push to `main` rebuilds the site.
4. Nightly data refresh: in the Pages project go to **Settings → Builds → Deploy hooks**, create a hook, and
   save its URL as the GitHub repo secret `CF_DEPLOY_HOOK`. `.github/workflows/nightly-rebuild.yml` pings it daily.
5. Optional: add a custom domain under **Custom domains**.

The build refuses to publish if HRSA's file has fewer than 15,000 sites, so a broken upstream file
leaves yesterday's site live.

## State, city and center pages (SEO)

`scripts/build_pages.py` (called by `build_data.py`) writes crawlable static pages from the same data:
`/state/`, `/state/<st>/`, `/city/<st>/<city>/`, `/center/<oid>/` (one per organization), the same under `/es/`,
and `sitemap.xml`. Each page has a canonical URL, hreflang alternates, JSON-LD (`MedicalClinic`,
`MedicalOrganization`, `BreadcrumbList`; never prices) and a link into the search. They are generated at build
time and git-ignored. Cloudflare Pages allows 20,000 files per deploy: the build drops `/es/` if it would not
fit, and `cf_build.sh` refuses to publish over the limit (about 15,800 files today).

## Usage counts (anonymous)

The page sends a few anonymous events to `/api/count` (`functions/api/count.js`), which adds 1 to a daily counter in the Cloudflare D1 database `fqhc-counts`. Stored per day: the event (search, call, directions, website, calculator, view), the first 3 ZIP digits or the state, how many centers were found (in buckets), whether any had prices, and the language. No IP address, cookie, user agent, household size, income or exact location is ever stored.

- Schema: `migrations/0001_counts.sql`. Config: `wrangler.jsonc` (Cloudflare reads the database binding from it).
- Gap report: `python3 scripts/usage_report.py [--since YYYY-MM-DD]` writes `.cache/usage/<today>.md`. It needs `npx wrangler@4 login` once.
- Known limits: opening or reloading a search link (`/?q=...`) counts as a new search. A typed ZIP of `00000` is stored as area `000`, so use another marker when you add test rows.
- Tests: `node --test tests/functions/*.test.mjs` and `python3 -m unittest discover -s tests -t .`
- Local check: `npx wrangler@4 d1 migrations apply fqhc-counts --local`, then `npx wrangler@4 pages dev`. In a git worktree, add `--d1 DB=<database_id>`, because wrangler doesn't find the config file there.

## Reports from visitors

Each center page ends with two plain forms (no JavaScript): "See a wrong price or detail? Tell us" and "Is this your center? Send us your sliding-fee schedule". Both post to `/api/report` (`functions/api/report.js`), which stores the center, the kind of report, what was typed and the day in the `reports` table of the same D1 database. No IP, cookie or user agent is stored. A reply email is accepted only on the schedule form, and is erased when the report is resolved. Spam (a hidden honeypot field, other-site posts, more than 5 a center or 200 in all per day) gets the same thank-you page and is not stored.

Nothing on the site changes from a report. `python3 scripts/reports.py` lists open reports (the pricing digest prints the same list); `--show <id>` shows one with its email; `--resolve <id> ...` marks it handled. A schedule link goes through the normal pricing pipeline.

- Schema: `migrations/0002_reports.sql`. Apply to production once: `npx wrangler@4 d1 migrations apply fqhc-counts --remote`.

## Services offered (UDS)

Center pages, city pages and search cards show the kinds of care each organization reported in HRSA's
yearly Uniform Data System (UDS) report: medical, dental, mental health, substance use, vision, and pharmacy
(on-site pharmacy staff). It is organization-wide, not per location, so the page says to call and ask which
locations offer it. About half of centers withhold this table; they, and centers not in the file, show
"not reported — call to ask". Nothing is ever hidden or filtered because of it.

- Data: `services/uds.json` (committed). The nightly build copies it to `public/data/services.json`.
- Refresh once a year, when HRSA posts the new UDS files (usually late summer or fall): download
  `H80-YYYY.xlsx` and `LAL-YYYY.xlsx` from https://data.hrsa.gov/data/download (Health Centers), then
  `python3 scripts/services/extract_uds.py H80-YYYY.xlsx LAL-YYYY.xlsx` (needs `pip install openpyxl`) and commit.
  The script stops with an error if HRSA renames or moves a column.

## Known limits / next ideas

- The map uses OpenStreetMap's public tiles. Their usage policy is meant for light use.
  If traffic grows, switch to a free-tier tile provider (e.g. Stadia, MapTiler, or self-hosted Protomaps).
- HRSA's site file has no services field; services come from UDS instead (see below), per organization only.
- Address search is ZIP and city only, by design (no third-party geocoder, no data leaving the browser).

## Phase 2: sliding fee (pricing) data

See `pricing/README.md`.

## License

- **Code:** MIT (see `LICENSE`).
- **Sliding fee schedule records** (`pricing/data/`): CC BY 4.0 (see `pricing/LICENSE.md`).
- **Source data:** the HRSA health center sites file and Census ZIP centroids are U.S. government works in the
  public domain.
