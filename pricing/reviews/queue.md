# Pricing decisions waiting outside the daily batch

Written by verify.py; publish.py never approves these. Decide with `review.py <oid> --approve --by <you>` or `review.py --reject <oid> --why "..."`; `outreach.py --month` drafts the emails for the first section.

## Contact the center (11)

| State | OID | Organization | Ask for | Note |
|---|---|---|---|---|
| FL | 0413190 | Treasure Coast Community Health, Inc. | For each service line (medical, dental, behavioral health, etc.): what does a patient pay, or what percentage discount do they get, in pay categories A–E (101–125%, 126–150%, 151–175%, 176–200% FPG)? Also: which services or visits does the $25 nominal payment for Category A (≤100%) apply to? | `.cache/pricing/triage_FL/0413190.md` |
| IN | 05E01285 | Adult & Child Health, Inc. | Which services does the sliding fee discount (Slides A-E: 100/80/60/40/20% off) cover: medical, dental, behavioral health, labs? Do Slide A patients (at or below 100% FPL) pay any nominal fee or minimum per visit? | `.cache/pricing/triage_IN/05E01285.md` |
| IN | 05E01356 | Neighborhood Health Center Inc | Which services (medical, dental, behavioral health, etc.) do the 2026 sliding fees cover: $5 nominal fee and $10/$15/$20 copays? Are labs or other items extra? What is the effective date? | `.cache/pricing/triage_IN/05E01356.md` |
| IN | 05E01414 | Centerstone Health Services Inc | Which services the per-visit sliding fee ($10/$25/$40/$55 per family member) applies to (medical, behavioral health, dental, or all visits), and the date the 2026 schedule took effect. | `.cache/pricing/triage_IN/05E01414.md` |
| IN | 05E01514 | Valley Oaks Health, Inc | Which services (medical, dental, behavioral health, etc.) does the sliding "Charge Per Service" ($20 nominal fee up to $40 at 176-200% FPL) apply to? And what date did this schedule take effect? | `.cache/pricing/triage_IN/05E01514.md` |
| LA | 0610680 | Innis Community Health Center Inc | Which services the 2026 sliding scale covers (for example a medical office visit, dental, behavioral health), and what the $20 flat fee pays for (per visit? labs or supplies extra?) | `.cache/pricing/triage_LA/0610680.md` |
| LA | 06E00021 | WINN Community Health Center Inc | Which services does the 2025 Trinity sliding fee schedule (Slides A–E) cover: medical, dental, behavioral health? Is the Slide A $20 nominal fee charged per visit, and does it cover labs and supplies? | `.cache/pricing/triage_LA/06E00021.md` |
| MA | 01E00272 | Island Health Inc. | Which services does the 2026 per-visit sliding fee ($5/$8/$10/$15/$20) cover (medical, dental, behavioral health, all visits)? What date does the 2026 scale take effect? | `.cache/pricing/triage_MA/01E00272.md` |
| NY | 021520 | Open Door Family Medical Center, Inc. | Your sliding fee amounts for patients between 101% and 200% of the poverty guidelines. | `.cache/pricing/triage_NY/021520.md` |
| NY | 02E01412 | Ehs, Inc. | Which services the discount chart covers, and the nominal per-visit fee at each level. | `.cache/pricing/triage_NY/02E01412.md` |
| PA | 03E01047 | Philadelphia Fight | The household income range (% of the Federal Poverty Guidelines) for each dental sliding fee level, Slide A through Slide F, and which year's poverty guidelines the schedule uses. | `.cache/pricing/triage_PA/03E01047.md` |

## Schema gaps (0)


## Needs human (19)

| State | OID | Organization | Why | Note |
|---|---|---|---|---|
| AL | 042850 | Rural Health Medical Program Inc | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_AL/042850.md` |
| CA | 099480 | Watts Healthcare CORP | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_CA/099480.md` |
| DE | 0314560 | La Red Health Center, Inc. | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_DE/0314560.md` |
| FL | 041750 | Suncoast Community Health Centers Inc | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_FL/041750.md` |
| FL | 042710 | Trenton Medical Center, Inc. | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_FL/042710.md` |
| IL | 05E00481 | Chestnut Health Systems Inc | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_IL/05E00481.md` |
| IN | 0517410 | Shalom Health Care Center Inc | A proposed fix could not be applied safely: fees[0].type must be 'flat', the most common type in types; fees[1].type must be 'flat', the most common type in types | `.cache/pricing/triage_IN/0517410.md` |
| IN | 0518280 | Northshore Health Centers, Inc | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_IN/0518280.md` |
| IN | 058660 | Community Healthnet Inc | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_IN/058660.md` |
| IN | 05E01099 | Jane Pauley Community Health Center, Inc. | A proposed fix could not be applied safely: fees[0].type must be 'flat', the most common type in types; fees[1].type must be 'flat', the most common type in types; fees[3].type must be 'flat', the most common type in types | `.cache/pricing/triage_IN/05E01099.md` |
| IN | 05E01303 | Tulip Tree Health Services of Gibson County, Inc. | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_IN/05E01303.md` |
| KY | 04E01421 | Monticello Medical Associates, Inc. | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_KY/04E01421.md` |
| LA | 060180 | Teche Action Board | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_LA/060180.md` |
| MA | 013600 | South Boston Community Health Center, Inc. | The source is Southeast Community Health Systems' schedule (Zachary, LA; shchc.org), not South Boston Community Health Center's. The site match is wrong, so the source must be re-matched. | `.cache/pricing/triage_MA/013600.md` |
| MI | 053160 | Thunder Bay Community Health Service Inc | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_MI/053160.md` |
| MI | 057030 | Center for Family Health | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_MI/057030.md` |
| OH | 05E00167 | City of Cincinnati | A proposed fix could not be applied safely: fees[0].type must be 'flat', the most common type in types; fees[1].type must be 'flat', the most common type in types; fees[2].type must be 'flat', the most common type in types; fees[3].type must be | `.cache/pricing/triage_OH/05E00167.md` |
| TN | 041330 | Community Health of East Tennessee, Inc. | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_TN/041330.md` |
| TX | 068160 | Heart of Texas Community Health Center Inc | No draft: the transcription failed its checks; a person must transcribe it. | `.cache/pricing/triage_TX/068160.md` |

## Rejected (14)

| State | OID | Organization | Why (re-check next sweep) | Note |
|---|---|---|---|---|
| CA | 091070 | San Francisco Community Clinic Consortium | Expired: printed effective April 1, 2025 – March 31, 2026. It is also SF DPH's county scale, not the consortium's own schedule. Re-check next sweep. | `.cache/pricing/triage_CA/091070.md` |
| CA | 091700 | Redwoods Rural Health Center, Incorporated | Expired: the schedule says it covers February 1, 2024 to January 31, 2025, and that end date has passed. Re-check next sweep. | `.cache/pricing/triage_CA/091700.md` |
| CA | 09E00066 | Central City Community Health Center, Inc | Expired: the schedule says it runs through January 31, 2026, and that date has passed. Re-check next sweep. | `.cache/pricing/triage_CA/09E00066.md` |
| CA | 09E01091 | The Asian Americans for Community Involvement of Santa Clara County, Inc. | Schedule is labeled FY 2023-2024 (period ended 2024-06-30) and uses 2023 guidelines; expired/stale; re-check next sweep. | `.cache/pricing/triage_CA/09E01091.md` |
| FL | 044310 | MCR Health Inc | Source is the Ryan White Part C program fee scale, not MCR Health's general sliding fee schedule (R3). | `.cache/pricing/triage_FL/044310.md` |
| GA | 042010 | Saint Joseph's Mercy Care Services, Inc. | Expired; re-check next sweep. All three source PDFs print "Effective for Feb 2022-Jan 2023", and that end date has passed. | `.cache/pricing/triage_GA/042010.md` |
| LA | 06E00261 | Hospital Service District 1 A | Stale: 2022 schedule using 2022 poverty guidelines, no printed end date, more than 3 years old. Re-check next sweep. | `.cache/pricing/triage_LA/06E00261.md` |
| LA | 06E01298 | Mercy Medical Health Center | Stale: the schedule uses the 2022 poverty guidelines, more than 3 years before today, and prints no end date. Re-check next sweep. | `.cache/pricing/triage_LA/06E01298.md` |
| MI | 050360 | Great Lakes Bay Health Centers | Expired; re-check next sweep. The schedule's printed fiscal year ended January 31, 2026, and today is 2026-12-15. | `.cache/pricing/triage_MI/050360.md` |
| MI | 05E01226 | Covered Bridge Healthcare of St. Joseph County, Inc | Stale: 2022 schedule (updated 03/21/2022, 2022 poverty guidelines), over 3 years old, no printed end date. Re-check next sweep. | `.cache/pricing/triage_MI/05E01226.md` |
| NY | 021510 | Sun River Health, Inc. | Stale; re-check next sweep. The schedule is dated 3/4/2022 and uses 2022 poverty guidelines, more than 3 years before today. | `.cache/pricing/triage_NY/021510.md` |
| OH | 05E00032 | Fairfield Community Health Center | Expired: schedule printed for 3/1/2024–2/28/2025; end date has passed. Re-check next sweep. | `.cache/pricing/triage_OH/05E00032.md` |
| TX | 060740 | United Medical Centers | Stale; re-check next sweep. Effective April 1, 2021, on 2021 poverty guidelines: more than 3 years old, with no printed end date. | `.cache/pricing/triage_TX/060740.md` |
| TX | 069730 | Dallas County Hospital District | This is Parkland Financial Assistance (PFA), a county hospital district's financial-assistance program co-pay list, not the health center's general sliding fee schedule (R3). | `.cache/pricing/triage_TX/069730.md` |
Rejected schedules are re-checked on the next sweep: a newer schedule replaces them.
