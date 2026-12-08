# Sliding-fee coverage: agent review, national discovery, FOIA, and center submissions

Date: 2026-12-08 · Status: approved by jheimlich 2026-12-08

## Intent

Community Health Finder shows people what they would actually pay at a nearby health center. Today only
2 of ~1,529 organizations have a verified fee schedule, every schedule needs a person to transcribe and
check it, and the crawler finds roughly 1 in 4. The goal is **a verified schedule for as close to every
organization as possible, kept current, with the owner (jheimlich) spending about a minute per batch
instead of checking every number.**

Why it is possible: every Health Center Program grantee must submit its current sliding fee discount
schedule (SFDS) to HRSA as Attachment 10 of its Service Area Competition application, and it must reflect
the current poverty guidelines. So the schedules exist and are public-interest records; they are just not
collected anywhere.

## Goals

1. An automated pipeline that discovers, transcribes, and double-checks schedules, and sends the human only
   real concerns.
2. National coverage: run discovery on all organizations, not just Tennessee.
3. A FOIA request to HRSA for every grantee's Attachment 10, to fill what discovery misses.
4. Freshness: detect when a source document changes or goes stale, and re-draft automatically.
5. A way for anyone to nominate a correction; it publishes only after the owner approves it **or** a
   verified employee of that organization submitted it.

## Non-goals

- A database server or admin app. Records stay as reviewed JSON files in git (see Storage).
- Accounts, tracking, or any server-side processing for patients using the finder. The patient-facing site
  stays static and key-free.
- Pharmacy schedules beyond what fits the current schema (optional, not a blocker).

## Anti-goals (failure even if it "works")

- **A wrong price goes live.** Someone might skip care over a number that is too high. Every safeguard
  below exists for this.
- Implying anyone can be turned away. (Existing guardrail; still applies.)
- Aggressive crawling: ignoring robots.txt, hammering small nonprofit sites, hiding who we are.
- Publishing submitters' personal details.

## Constraints

- Existing guardrails in `pricing/README.md` stay: source link, schedule year, "confirm with the center",
  staleness flag at ~15 months, build refuses invalid published records.
- `validate.py` stays the hard gate; `schema.json` is the record contract (extended below).
- Hosting stays free: Cloudflare Pages (+ Pages Functions / KV / Turnstile free tiers for part C only).
- Pipeline scripts are Python. The site build stays standard-library only; pipeline-only dependencies
  (Playwright, Anthropic SDK) are allowed but must not be needed by `scripts/build_data.py` or `cf_build.sh`.
- **Subscription first, API second** (owner decision): model work (discovery, both transcription passes)
  runs through the owner's Claude Code subscription — headless `claude -p` driven by the pipeline on the
  owner's Mac — until its usage limits are the bottleneck. Only then switch to the Claude API. The model
  step therefore sits behind one small interface with two backends (`claude-code`, `api`), chosen by flag.
- Batches are sized to fit one subscription usage window (one state, or ~30–50 organizations) and must be
  resumable: a batch that hits a usage limit stops cleanly and continues after the reset, skipping work
  already done.
- API backend (later): key lives only in GitHub Actions secrets / the owner's local env, never in the site.
  Budget about **$100/month**; the pipeline stops when a configured per-run dollar cap is reached. Use batch
  pricing where latency doesn't matter.
- The repo is public (free GitHub Actions minutes). Non-model jobs (monthly source-hash checks, builds) run in
  Actions; model work runs locally on the subscription until the API backend is turned on.

## Approaches considered

| | What | Trade-off | Decision |
|---|---|---|---|
| A | Agent-driven discovery + double transcription + rule checks | Fast (days–weeks), likely 50–70% coverage (unproven); runs on the owner's subscription first, then ~$100/mo API | **Build first** |
| B | FOIA request to HRSA for all Attachment 10s | Near-total coverage, but months to arrive, some copies up to 3 years old, possible redactions | **File now, ingest when it arrives** |
| C | Center/user submissions with employee verification | Freshest data, slow to accumulate, needs a small backend | **Build after A** |
| — | Fully automatic publishing when agents agree | Removes the human entirely; owner chose to keep one-click approval | Rejected |
| — | Real database (Postgres/D1) as source of truth | Adds hosting and loses git's per-record history and review | Rejected for records; KV used only for transient part-C state |

## Design

### Pipeline overview

```
discover (agent)  ──► candidate docs (.cache)  ──► transcribe pass 1 ─┐
                                                   transcribe pass 2 ─┴► compare + rule checks ──► draft + report
                                                                                     │
                       GitHub PR "Pricing batch <date>: N clean, M concerns" ◄────────┘
                                         │
                owner comments "/approve clean" (or per-oid) ──► workflow stamps verified_by, moves to pricing/data/, merges ──► site rebuilds
```

### 1. Transcription and verification (the core; build first)

- **Two independent passes** over the same source PDF (or page). Pass 1 and pass 2 use different prompts,
  and pass 2 never sees pass 1's output. Both use Claude with the PDF given directly as a document input.
  Both emit a record in the existing schema.
- **Compare**: tiers, every amount, fee types, and the primary rows must match exactly. Labels and notes may
  differ in wording. Any numeric disagreement is a concern.
- **Rule checks** (beyond `validate.py`), each producing a concern with a plain-English reason:
  - the schedule's income table doesn't match `pricing/fpg.json` for its stated `fpg_year`;
  - `fpg_year` is behind the current guideline year (after Feb 15) **and** `source_kind` is not
    `hrsa_foia` (FOIA copies are expected to be older; see FOIA). *(Builder-check call.)*
  - no stated effective date;
  - last tier is not 200% FPG, or the first tier isn't ≤100%;
  - a flat fee goes *down* as income rises, or a percent discount goes *up*;
  - a headline (primary) price is above a sanity limit (configurable; start at $100 for a standard visit);
  - more than one plausible schedule was found (e.g. a March and a July version) and the newer wasn't
    obviously chosen;
  - source is not on the organization's own domain, an HRSA/FOIA source, or a file host (e.g. a
    site-builder CDN) **linked from a page on the organization's own domain**. The linking page is
    recorded as `found_on`. *(Builder-check call: Christ Community's verified PDF lives on Webflow's CDN.)*
  - a submission changes any headline price on an already-published schedule by more than 25%;
  - parts of the document were left out (e.g. a pharmacy page), noted by either pass.
- **Accuracy gate before scaling** *(builder-check call)*: run the pipeline on the two human-verified
  Tennessee records and the other TN candidates.
  - "Reproduce exactly" means identical tiers (`max_fpg`), fee types, and every amount for every row
    that appears in the verified record. Row splitting, service mapping and headline (`primary`) choices
    may differ; differences are listed in the report for the owner to judge, not counted as failures.
  - Exit bar to go national: both verified records reproduced exactly, and on the other TN drafts the two
    passes agree on every number for at least 80% of documents. If not, iterate on prompts before phase 3.
  - Also report actual cost per document and per organization, used to set the national budget.
- **Output**: a draft in `pricing/drafts/<oid>.json` plus a per-batch report (`pricing/reports/<date>.md`)
  listing clean drafts and concerns, each concern with oid, row, the two values, and the reason.

### 2. Discovery agent (national)

- Keep `discover.py` (cheap, polite) as stage 1. For organizations where it finds no strong candidate,
  stage 2 uses a Claude agent with web search plus a headless browser (Playwright) for JavaScript-built
  sites, limited to the org's own domain and HRSA.
- Politeness rules from the current crawler apply to our own fetching: honor robots.txt, ≥1 s between
  requests per site, small page budget, descriptive User-Agent.
- Record why discovery failed per org (no website, blocked, nothing posted) in the batch report; those orgs
  become the FOIA/submission backlog.
- Runs by state so batches stay reviewable (~30–150 orgs each).

### 3. Approval flow (the owner's minute)

- The owner starts a batch locally (`scripts/pricing/run_batch.py --state XX`, name left to the builder); it
  runs discovery and transcription on the subscription, then opens one PR per batch with drafts and the
  report. Scheduled non-model jobs (hash checks) run in GitHub Actions and open their own PRs/issues.
- Owner comments `/approve clean` to approve every draft with zero concerns, or `/approve <oid> …` for
  specific ones after reading their concerns. A workflow (only acting on comments from the repo owner)
  stamps `status: verified`, `verified_by: <commenter>`, `verified_on`, moves files to `pricing/data/`,
  runs `validate.py`, and merges.
- `review.py` keeps working locally as the manual path.

### 4. Freshness

- **Monthly**: re-fetch every published record's `source_url`; store and compare a `source_sha256`. Changed
  → re-run transcription → new draft in the next batch. Dead link → concern, and rediscover.
- **January/February**: after HHS publishes new guidelines, update `pricing/fpg.json` (manual, one PR) and
  rediscover all records whose `fpg_year` is behind. The site keeps showing them with the existing
  "may be out of date" flag until replaced.

### 5. FOIA (B)

- Draft a request to HRSA for the most recent SAC/SAC-AA Attachment 10 (SFDS) for every current Health
  Center Program awardee, in electronic form, with a public-interest fee waiver request. Saved in
  `docs/foia/hrsa-sfds-request.md`. **The owner files it** (it goes out under their name).
- When documents arrive: store the PDFs publicly at `public/sources/hrsa-foia/<oid>.pdf` so `source_url`
  stays a working link, and run them through the same transcription pipeline. An old guideline year does
  **not** block `/approve clean` for FOIA copies; instead the site labels them (below). *(Builder-check
  call: otherwise ~1,000 records would need one-by-one review.)*
- **Staleness flag change** (`build_data.py`): a schedule is shown as "may be out of date" if its
  `effective` date is more than ~15 months old **or** its `fpg_year` is behind the current guideline year
  after Feb 15. FOIA-sourced cards also say "From HRSA records". This strengthens an existing guardrail.
- A newer schedule found on the center's site always wins over a FOIA copy.

### 6. Submissions and nominations (C)

- Every result card gets a link: "Is this out of date? Send the current schedule." It opens a form:
  file upload or link, optional note, and an email. Protected by Cloudflare Turnstile.
- **Source for submissions** *(builder-check call)*: a public link is preferred and becomes `source_url`.
  An uploaded file is published only if the submitter ticks "this is a public patient-facing document and
  may be posted", and the owner (or the employee-verified path) accepts it; it is then served at
  `public/sources/submissions/<oid>-<date>.pdf`. Uploads without that consent can be used to prompt a
  rediscovery but are never published and are deleted after 30 days.
- Backend: a Cloudflare Pages Function. Pending submissions are held in Workers KV for up to 30 days.
- **Verified employee**: if the email's domain matches the organization's website domain (from the HRSA
  file), we send a one-time confirmation link. Confirmed → the submission is a verified-employee
  submission.
- Every submission runs through the same two-pass transcription and rule checks.
  - Verified employee + no concerns → published automatically, `verified_by: "employee:<domain>"`.
    (A >25% headline-price change versus the published record is a concern, so the biggest changes always
    reach the owner.)
  - Anything else (public nominee, or any concern) → goes into the next batch PR for the owner.
- Submitter email is used only for confirmation, never committed or published, and deleted from KV
  after confirmation or expiry.

### Schema changes

Add to `schema.json` and `validate.py`:
- `source_sha256` (string) — hash of the source document when transcribed.
- `source_kind` (`center_site` | `hrsa_foia` | `submission`).
- `found_on` (URL) — the organization's page that links to an off-domain source file.
- `verified_by` may now be a GitHub username **or** `employee:<domain>`.
- `extracted_by` may list both passes (e.g. `"model:claude-opus-5-5 x2"`).

### Phasing

1. Transcription + double-check + rule checks + batch report; accuracy gate on Tennessee. FOIA draft.
2. Batch PR + `/approve` workflow.
3. Discovery agent; national run state by state.
4. Freshness jobs (monthly hash check, January rollover).
5. Submissions (C).

### Success

- Coverage: share of organizations with a verified schedule, reported in `meta.json` and each batch report.
- Zero known wrong published prices (any reported error is a P0 and triggers a review of how it passed).
- Owner time: about one minute per batch for clean drafts.

## Left to the builder

- Exact prompts, the model for each pass (default: latest Opus for both passes; on the API backend consult the
  `claude-api` skill for model IDs, PDF input, batches and tool use), and concurrency within a batch.
- How the discovery agent is structured (Claude tool-use loop vs. a fixed search-then-browse script).
- The confirmation-email sender for part C (any free-tier transactional sender or Cloudflare Email).
- Report formatting and PR wording.
