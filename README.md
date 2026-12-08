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
                     GitHub Action (nightly) ────────┴──► GitHub Pages (static hosting, free)
                                                                 │
                     Browser: index.html + app.js ◄──────────────┘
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

1. Create a GitHub repo and push this folder.
2. Go to **Settings → Pages → Source: GitHub Actions**.
3. The workflow in `.github/workflows/deploy.yml` builds the data and publishes the site.
   It runs on every push and again every night.
4. Optional: add a custom domain in the Pages settings (about $12/yr).

Cloudflare Pages, Netlify, and Vercel also work. Set the build command to `python3 scripts/build_data.py`
and the output directory to `public`.

## Known limits / next ideas

- The map uses OpenStreetMap's public tiles. Their usage policy is meant for light use.
  If traffic grows, switch to a free-tier tile provider (e.g. Stadia, MapTiler, or self-hosted Protomaps).
- HRSA has no services field (dental, behavioral health, pharmacy) in this file.
  UDS data reports services at the organization level and could be joined in later.
- Address search is ZIP and city only, by design (no third-party geocoder, no data leaving the browser).

## Phase 2: sliding fee (pricing) data

See `pricing/README.md`.
