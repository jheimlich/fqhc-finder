# Gap map: data sources and design options (research, 2026-12-09)

Goal: show where people need low-cost care but access is thin, overlaid with our own anonymous usage counts (`counts` table: day, event, zip3, state, found bucket, priced). This will help us decide where to put effort and serve as public evidence that these resources are needed.

How this was checked: download pages and file headers were fetched on 2026-12-09. Anything marked **(unverified)** was not confirmed against a primary source.

## Datasets

### 1. HRSA GeoCare Navigator ZCTA layer (formerly UDS Mapper). Best single source.
- **What it measures:** for each ZCTA, health center patients from UDS "patients by ZIP" reporting (`USERS_ALL_COMB`), residents below 200% FPL (`ACSG_200FPL_POP`), the share of those residents a health center serves (`PEN_LOWI_COMB`), **low-income residents not served by any health center** (`UNSRVD_LOW_COMB`), uninsured % (`ACSG_NOINS_PCT`), and the number of health center organizations serving the ZCTA (`TOT_GRANTEES_COMB`). It also has CDC/BRFSS indicators such as "no usual source of care." Field definitions are in [About the Data](https://data.hrsa.gov/DataDownload/GeoCareNavigator/AboutTheData.pdf). "Not served" = low-income residents minus health center patients. HRSA calls it an estimate because UDS has no income field by ZIP. Health centers that report 10 or fewer patients from a ZIP put them under "Other", and the layer only counts organizations with 16+ patients there.
- **Geography:** ZCTA (33,791 records).
- **Cadence and vintage:** updated yearly in the fall. The PDF says UDS 2025 and ACS 2020-2024, next update Fall 2027. However, the live layer's `DW_RECORD_CREATE_DT_TXT` is 2024/10/24, so the service may still hold an older vintage **(vintage unverified)**.
- **Format and size:** ArcGIS REST, queryable without a key: `https://gisportal.hrsa.gov/server/rest/services/udsmapper/ZCTA/MapServer/0/query?where=1=1&outFields=ZCTA_CODE,ACSG_200FPL_POP,USERS_ALL_COMB,UNSRVD_LOW_COMB,PEN_LOWI_COMB,ACSG_NOINS_PCT&returnGeometry=false&f=json`. The page size is 2,000 records, so a full pull takes about 17 calls with `resultOffset`. Tested: ZCTA 05401 returns 10,389 people below 200% FPL, 7,989 patients, and 2,400 not served. Search results also mention a 37 MB XLSX, "2024 UDS HCP and Population All ZCTAs", on [GeoCare Resources](https://data.hrsa.gov/GeoCareNavigator/Resources). That page listed only ZIP-to-ZCTA crosswalks when fetched **(XLSX unverified)**.
- **License:** a U.S. government work, so public domain (17 U.S.C. 105). Neither the HRSA download pages nor the [FAQ](https://data.hrsa.gov/about/faq) state any terms. Redistributing derived numbers with a citation should be fine. The REST endpoint is undocumented for public use and could change **(terms unverified)**.
- **Join:** ZCTA to ZIP3 is the first 3 digits of the ZCTA code, with no crosswalk needed. ZIP3 to state is nearly 1:1, so take the state with the most population.

### 2. HRSA health center sites (already used)
- [Health_Center_Service_Delivery_and_LookAlike_Sites.csv](https://data.hrsa.gov/DataDownload/DD_Files/Health_Center_Service_Delivery_and_LookAlike_Sites.csv) is a 12.6 MB CSV of points, refreshed daily, public domain. With the Gazetteer ZCTA centroids we already download ([2024_Gaz_zcta_national.zip](https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_zcta_national.zip)), the build can compute "sites within 25 mi of each ZCTA" using the same rule the site uses.

### 3. Census ACS 5-year (2020-2024)
- **What it measures:** population by income-to-poverty ratio (table C17002; below 200% FPL = total minus `C17002_008`) and uninsured rate (S2701 / B27010).
- **Geography:** ZCTA, county, state, tract.
- **Cadence and vintage:** yearly. 2020-2024 was [released 2026-01-29](https://www.census.gov/programs-surveys/acs/news/updates.html), and 2021-2025 is expected around Dec 2026 or Jan 2027 **(date unverified)**.
- **Format:** [API](https://www.census.gov/data/developers/data-sets/acs-5year.html), for example `https://api.census.gov/data/2024/acs/acs5?get=C17002_001E,C17002_008E&for=zip%20code%20tabulation%20area:*`. **Tested: the API now returns a redirect to `missing_key.html` when no key is sent.** A free key is required, and the build would need it as an environment variable. The whole-ZCTA pull is about 1-2 MB of JSON.
- **License:** public domain.
- **Join:** same as GeoCare, ZCTA to ZIP3 by prefix. GeoCare already includes these ACS numbers, so this is only needed if we want independence from HRSA's service.

### 4. HPSA (primary care, dental, mental health)
- **What it measures:** designated shortage areas, populations and facilities, with HPSA score, designation population, % below 100% FPL, and rural status.
- **Geography:** county, census tract, county subdivision, or point (facility HPSAs carry lat/long). Rows are designation components.
- **Cadence:** refreshed daily, last updated 2026-12-09.
- **Files:** CSVs [PC](https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_PC.csv) (42.6 MB), [Dental](https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_DH.csv) (23.7 MB), and [MH](https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_MH.csv) (20.3 MB). Boundary shapefiles are 110-270 MB each.
- **License:** public domain.
- **Join:** the "State and County FIPS" field gives county, and county maps to ZIP3 through the [Census 2020 ZCTA-county relationship file](https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt) (area-weighted, verified to download) or the HUD-USPS ZIP-COUNTY file (below). Tract-component HPSAs would need ZCTA-tract weights. A county or state roll-up of "HPSA designation population" is the practical form.

### 5. MUA/P
- **What it measures:** medically underserved areas and populations, with IMU score, % below poverty, % age 65+, infant mortality, and providers per 1,000 people.
- **Geography:** county, county subdivision, or tract components.
- **Cadence:** updated 2026-12-09.
- **File:** [MUA_DET.csv](https://data.hrsa.gov/DataDownload/DD_Files/MUA_DET.csv), 8.4 MB, public domain.
- **Join:** same as HPSA. MUA/P designations are old (many date to the 1970s-90s), so this is weaker as a "current need" signal.

### 6. Area Health Resources Files (AHRF)
- **What it measures:** about 6,000 county variables, including provider counts, health center counts, population, poverty, and insurance.
- **Geography:** county, plus a separate state/national file.
- **Cadence and vintage:** yearly. The current release is 2025-2026, built on CY2024 data, and was posted 2026-12-03.
- **Files:** [county CSV zip](https://data.hrsa.gov/DataDownload/AHRF/AHRF_COUNTY_DATA_CY2024_CSV.zip) (14.9 MB) and [state CSV zip](https://data.hrsa.gov/DataDownload/AHRF/AHRF_SN_DATA_CY2024_CSV.zip) (132 KB).
- **License:** public domain. HRSA's AHRF page says "Usage limitations: None" (per search snippet).
- **Join:** the state file joins directly. The county file needs the county-to-ZIP3 crosswalk above. Best used for state-level context such as primary care physicians per 100k.

### 7. UDS health center program data (organization level)
- [H80-2025.xlsx](https://data.hrsa.gov/DataDownload/StaticDocuments/H80-2025.xlsx) (27.7 MB) and [LAL-2025.xlsx](https://data.hrsa.gov/DataDownload/StaticDocuments/LAL-2025.xlsx) cover each grantee: patients, % at or below 100%/200% FPL, uninsured %, and services. They are updated yearly (posted 2026-07-30) and are public domain.
- **Geography:** one row per organization (its headquarters), not per service area. This is useful for site detail pages (it also fills the README's "no services field" gap) but poor for a gap map. The ZCTA-level patient view is item 1.

### 8. Others commonly used
- **SAHIE** (Census): model-based uninsured rates for counties and states, with income splits (≤138%, ≤200%, ≤250%, ≤400% FPL; the 200% cut is **unverified** on the current tool). The latest is data year 2024, [released 2026-08-06](https://www.census.gov/newsroom/press-releases/2026/sahie-uninsured-rates.html). It is public domain and more precise than county ACS for small counties. Join: state directly; county via crosswalk.
- **CDC PLACES ZCTA**: modeled BRFSS measures such as "no routine checkup", "lack of health insurance", and "cost barrier". [2025 release](https://catalog.data.gov/dataset/places-zcta-data-gis-friendly-format-2025-release-ace75) (data.cdc.gov `kee5-23sr`), a CSV, public domain. Joins to ZIP3 by prefix.
- **HUD-USPS ZIP crosswalk** ([huduser.gov](https://www.huduser.gov/portal/datasets/usps_crosswalk.html)): ZIP to county, tract, or CBSA, weighted by residential addresses, quarterly. It **requires a free HUD User login**, and its redistribution terms are **unverified**. It is only needed if county data must be weighted by addresses rather than land area. For us, the Census ZCTA-county relationship file (public domain, no login) is good enough.
- **HRSA ZIP-to-ZCTA crosswalk** ([2025](https://data.hrsa.gov/DataDownload/GeoCareNavigator/ZIPCodetoZCTACrosswalk2025UDS.xlsx), 1.4 MB XLSX): maps PO-box and point ZIPs to ZCTAs. Useful because users type ZIPs, not ZCTAs. Our ZIP3 grain mostly makes it unnecessary.

**Grain summary:** ZCTA sources (GeoCare, ACS, PLACES, our distance calculation) roll up to ZIP3 by prefix for free. County sources (HPSA, MUA/P, AHRF, SAHIE) need the ZCTA-county relationship file. State sources join directly. No official ZIP3 boundary file exists **(I know of none)**, so a ZIP3 map uses points or dissolved ZCTA shapes.

## Design options (ranked by value/effort)

### A. ZIP3 "unserved need" bubble map plus our zero-result searches. **Build first.**
- **Build** (`scripts/build_gaps.py`, stdlib only):
  1. Page through the GeoCare ZCTA layer, about 17 `urllib` calls.
  2. Sum `ACSG_200FPL_POP`, `USERS_ALL_COMB` and `UNSRVD_LOW_COMB` by ZCTA prefix.
  3. Compute the population-weighted ZIP3 centroid from the Gazetteer file we already fetch.
  4. Add "HRSA sites within 25 mi of the centroid" from the sites CSV.
  5. Join `usage_report.py`'s `gaps_zip3` and `no_prices_zip3` results: searches, % with 0 / no_place results, and % with no priced center.
  6. Write one `public/data/gaps.json` (about 900 rows, roughly 60-100 KB).
- **Page:** one `public/gaps.html` with the Leaflet we already load. Circle area shows low-income residents not served. Circle color shows people below 200% FPL per site within 25 mi. A ring or outline marks ZIP3s where our searches found nothing nearby. A sortable table sits below the map for accessibility and for citing in grant applications.
- **Cost:** 2 files, far under the 20,000-file limit.
- **Why first:** the need layer means something from day one, even while our traffic is small, and the usage overlay gains value as counts grow. It answers both questions: where to add price schedules (high searches with priced = 0) and where centers are missing (high not-served with few sites). The numbers come from HRSA's own published method, which makes them credible as evidence.
- **Risks:**
  - The REST service is undocumented, so keep the last good pull in `.cache` and fail soft.
  - The vintage is uncertain, so show the vintage on the page.
  - Rural ZIP3s cover huge areas, so a centroid is a coarse stand-in for "within 25 mi."

### B. State choropleth: need vs. our reach. Lowest effort, lowest resolution.
- **Data:** for each state, people below 200% FPL (ACS or GeoCare sum), HPSA primary care designation population (sum of the HPSA CSV), SAHIE uninsured rate, our searches per 100k low-income residents, % zero-result, and % unpriced.
- **Build:** a states GeoJSON (Census cartographic boundary file `cb_2024_us_state_20m`, about 1 MB once simplified; convert it once and commit it) plus `states.json`.
- **Value:** good for an "about / impact" page and for outreach to state primary care associations. It can't point to specific towns, and with low traffic its per-state rates will be noisy. It can live as a tab on the same page as A once A exists.

### C. ZCTA choropleth with HPSA/MUA overlays. Highest value per pixel, highest effort. Defer.
- A true small-area choropleth needs ZCTA polygons. The national 500k-scale file runs to tens of MB, which means either PMTiles (a single file, but it must stay under Cloudflare Pages' 25 MiB per-file cap and needs a JS reader) or about 900 per-ZIP3 GeoJSON tiles. Simplifying the geometry is not practical in stdlib Python.
- HPSA boundaries add 110-270 MB of shapefiles.
- GeoCare Navigator already serves exactly this map, so we could link to it instead of rebuilding it.

## Decisions for the owner
1. **Public or private?** Publishing per-ZIP3 usage counts needs a floor. Suggestion: aggregate at least 90 days and suppress cells with fewer than 10 searches, or show only "had zero-result searches: yes/no".
2. **Which need metric?** HRSA's "low-income not served" (credible, but it depends on HRSA's service), or our own figure from ACS plus the sites file (reproducible, but needs a Census API key in the build). Recommendation: HRSA first, with the ACS route as a fallback.
3. **Refresh cadence.** Need data changes yearly. Usage counts change daily, but a monthly rebuild is enough, and `usage_report.py` needs a wrangler login, so the refresh is a manual or local step, not a Pages build step.
4. **Scope of "access".** Count only HRSA FQHC sites, or also look-alikes, free clinics and other safety-net clinics? It affects what "thin" means.
5. **Evidence framing.** Decide whether the page claims "unmet need" (HRSA's estimate) or "searches without results" (our observation), and keep the two labeled separately.
