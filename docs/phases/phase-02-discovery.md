# Phase 2 — Job discovery and company registry

**Estimate:** 3–5 days  
**Goal:** Find useful jobs today, with deterministic fetching and no AI.

- [x] Seed 10–20 relevant employers using verified official career links; prioritize Indian internships and fresher roles.
- [x] Implement permitted Greenhouse job discovery and, if time/access permits, one simple Lever or Ashby discovery integration. Discovery does not imply submission permission.
- [x] Add manual official job-link entry for unsupported sources. Store employer, source/posting/requisition IDs, title, description, location, type, URL, posted date when known and last checked.
- [x] Normalize jobs and update existing records. Deduplicate by stable employer/source IDs; use title/location similarity only as a review signal.
- [x] Handle pagination, rate limits and transient failures. Confirm closure after successful source checks; recheck availability before applying.
- [x] Provide refresh, job search and a last-sync indicator. Add optional local scheduling (e.g., every 4–6 hours within source limits).
- [x] Record official website, ATS, permitted access method and source health in a company registry.
- [x] Document Darwinbox, Keka, Zoho Recruit and Freshteam as investigation targets, not assumed public feeds. Use manual links, permitted public pages, partnerships or licensed aggregators where needed.

**Done when:** At least 10 verified companies are registered, one permitted automated feed works, manual links work, and three successive sync tests do not duplicate or wrongly close jobs.

Start a seven-day sync observation when practical. Continue Phase 3 while it runs; review failures before unattended automation. Grow to 50 companies during personal use, then toward 100–200 before beta and 500 after launch if useful coverage justifies it.

## Verification — 2026-12-11

The Companies screen lists 12 verified official careers pages. Three Greenhouse boards and one Lever board provide live jobs. Eight additional employers have manual careers links. The registry lives in `jobyukti/discovery/companies.py`; public API evidence and access scope are in [platform permissions](../PLATFORM_PERMISSIONS.md).

Three successive live refreshes produced the same 103 employer/board/posting identities each time, with zero unexpected closures: HackerRank 30, Enterpret 16, Razorpay 20 and Drivetrain 37. These counts are an observation baseline, not a guarantee of ongoing availability. The app saved the results under the ignored data directory.

18 tests passed with SQL statements denied. Coverage includes successive and incomplete snapshots, separate same-title postings, metadata updates, closure and reopening, rate limiting, transient failure, Lever page boundaries, manual updates, search, and manual entry through the app. Missing feed entries require two complete successful checks before closure. Rechecking a listing reads its company feed again. Manual availability requires a human visit.

The refresh command and optional six-hour Task Scheduler setup are in the README. The first observation was recorded on 2026-12-11. Seven days of source health have yet to be observed; no unattended schedule was installed. The Phase 2 completion criteria are met.
