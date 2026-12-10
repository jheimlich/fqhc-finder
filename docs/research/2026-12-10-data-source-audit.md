# Data source audit: is there sliding fee or price data we haven't used? (2026-12-10)

Three parallel searches covered HRSA, other federal sources, and non-government sources, before filing
the FOIA request in `docs/foia/hrsa-sfds-request.md`.

## Answer

**No one publishes health center sliding fee discount schedules (SFDS) at scale: not HRSA, not other
federal agencies, and not anyone else.** Our 26 hand-transcribed organizations are probably the largest
current, structured public set. The schedules exist in one place, HRSA, as Attachment 10 of each
awardee's Service Area Competition (SAC) application. **HRSA has released SFDS in full three times
before**, so the FOIA request is the right next step, and those precedents now support it.

## FOIA precedents (checked in HRSA's own FOIA logs, FY16–FY25)

| Tracking | Filed → closed | Subject | Result |
|---|---|---|---|
| 19F067 | 2018-12-19 → 2019-01-31 | Sliding Fee Discount Program documents | Full Release |
| 19F069 | 2018-12-20 → 2019-01-31 | Sliding Fee Discount Program documents and Fee Schedules | Full Release |
| 22F128 | 2022-02-18 → 2022-10-28 | Most recent SFDS for Maryland FQHCs | Full Release |
| 22F281 | 2022-07-27 → 2022-10-28 | FQHC Form 5A for 50 entities | Full Release |
| 20F041 (MuckRock) | 2019-12-02 → 2019-12-10 | 2018 SAC Forms 1A and 6A | Partial Release |
| 18F087, 22F028 | 2018, 2021–22 | Whole SAC applications | Partial Release |
| 19F111, 19F265 | 2019 | SAC applications | Closed / denied |

What this shows: narrow requests for named attachments get released, while requests for whole
applications get partial releases or denials. Three requests for SFDS also meet the "frequently
requested" test (5 U.S.C. § 552(a)(2)(D)), so the request now asks HRSA to post the collection
proactively. Logs are at hrsa.gov/sites/default/files/hrsa/foia/foia-log-fy-NN.xlsx (hrsa.gov blocks
automated fetches; we read Wayback copies).

## Useful data we don't use yet (none of it is prices)

1. **UDS organization workbook** (data.hrsa.gov `StaticDocuments/H80-2025.xlsx`, `LAL-2025.xlsx`; annual;
   joins by BHCMIS ID or grant number). Highest value:
   - Table 4: patients by income (≤100%, 101–150%, 151–200%, >200% of the poverty level) and uninsured
     counts. Public for nearly all centers.
   - Table 9D line 13: self-pay charges and **sliding fee discount dollars**. Released only where the
     center consents (about 54% of awardees in 2022). This measures how much a center discounts, not
     what a patient pays.
   - Table 5: staff and visits by service (dental, mental health, substance use, vision, pharmacy).
     This would let center pages say which services an organization offers. About 58% consent.
   - OtherDataElements: telehealth use, by service.
2. **CMS FQHC cost report** (HCRIS CMS-224-14, 71 MB, quarterly). Worksheet F-1 has a combined
   "allowances and discounts" total, which mixes sliding fees with insurance write-downs. Worksheet S-1
   carries the HRSA grant number. Only centers that bill Medicare file it. Weak; UDS 9D is better.
3. **Missing sites:** IHS, tribal (638) and urban Indian facilities appear in the IHS locator export
   and in CMS FQHC Enrollments, but not in HRSA's site file. Eligible American Indian and Alaska Native
   patients pay nothing there, so these need their own label, not a sliding fee.
4. **Gap-map context** (private until the 2027-03-09 review): Census SAHIE uninsured counts by county
   and income; UDS Table 4; HRSA service-area-status workbooks (which centers serve which ZIP codes).
5. **Federal Audit Clearinghouse** (api.fac.gov, keyed by EIN): single-audit findings sometimes name
   sliding fee program failures. Possibly a "confirm with the center" signal; low priority.
6. **NPPES** (NPI registry API): alternate names and phone numbers. Its FQHC taxonomy flag is unreliable.

## Checked and ruled out

- **HRSA:** all 17 dataset groups on data.hrsa.gov/data/download (workforce, shortage areas, Ryan White,
  organ transplant, patient survey, and others). The findahealthcenter backend API
  (`data.hrsa.gov/HDWLocatorApi/...`) has the same 23 fields as our CSV. The gisportal ArcGIS layers repeat
  the CSV. Site-visit (OSV) reports are released only partially, on request.
- **Federal:** Medicare PPS and state Medicaid rates are payments to the center, not patient prices.
  The hospital price-transparency rule doesn't cover FQHCs. Transparency in Coverage files hold insurer
  rates. Care Compare has nothing at FQHC level. 340B OPAIS lists pharmacies, not prices. IRS 990s have
  no sliding fee line. USAspending, grants.gov and SAM publish no application attachments. data.gov and
  healthdata.gov had nothing.
- **Non-government:**
  - About 100 GitHub repositories; the closest similar project, CareMap (Nov 2026), uses only HRSA's
    site file. ClinX (CC BY 4.0) is a UDS/HCRIS pipeline with no SFDS.
  - Kaggle, Hugging Face, Zenodo, Dataverse, data.world and OSF.
  - Directories with only a yes/no sliding-scale flag: NeedyMeds, freeclinics, 211/Open Referral, and
    the Arizona state "Sliding Fee Scale" map. findhelp has the same flag, and its terms forbid reuse.
  - Turquoise, Healthcare Bluebook, FAIR Health, Sesame and GoodRx (hospital or cash prices only).
  - NACHC and state PCA templates, with no member data.
- **Research:**
  - GAO-13-754 (2013) has dental SFDS amounts for 18 centers from 2012 data: public domain, but
    historical only.
  - Saloner et al. (Health Affairs 2015/2018) secret-shopper price quotes, 2012–16, are unpublished.
  - Southern Nevada board decks show 6–9 local centers benchmarking fees against each other every year.

## Lessons for the pipeline

- Expect varied formats (flat fees mixed with percent discounts, combined or contracted services). The
  per-level `types[]` and "ask the center" rules already handle this.
- Schedules go stale each year when the poverty guidelines update. Plan a yearly refresh, possibly a
  yearly FOIA follow-up.
- Records HRSA releases are public domain. Don't seed data from directories, whose licenses vary or
  forbid reuse.
- For centers HRSA doesn't cover, asking the center directly is a proven route (GAO did this).

## Not reached

- **Blocked to automated tools:** hrsa.gov and bphc.hrsa.gov (403; Wayback copies used), foia.gov
  search, and MuckRock (bot check; the HRSA log answered the one question it raised).
- **Not downloaded:** H80-2025 (29 MB) and HCRIS (71 MB); the field names come from H80-2022 and
  LAL-2025.
- **Unverified:** the OMB Compliance Supplement text for 93.224.
