# Roadmap: JobYukti

**Project title:** JobYukti — Intelligent AI Job Application Platform

**Tagline:** Don't apply more. Apply right.

## Goal

Find relevant jobs quickly, explain eligibility, prepare accurate applications and automate submissions only when authorized and permitted. Start with Indian students, freshers and early-career candidates. Optimize application quality, time saved, cost and reliable tracking rather than application volume.

## Build order

| Stage | Phases | Outcome |
|---|---|---|
| A — Quick personal job finder | 0–3 | Usable in 2–3 weeks; discover, filter, rank and open relevant jobs |
| B — Personal application engine | 4–7 | Preview confirmed form answers, approve individual applications, or explicitly enable automatic submission. |
| C — Dogfooding | D | Use it personally before inviting others |
| D — Multi-user and free beta | 8–11 | Secure web app, admin tools, more platforms and measured beta |
| E — Commercial launch | 12 | INR subscriptions, billing and refunds after beta |
| F — Expansion | 13–14 | Broader Indian coverage and evidence-based improvements |

Start using the finder as soon as Phase 3 passes; continue using it while building Phases 4–7. Do not wait for automation to begin applying manually.

## Phase files

Open only the active phase file and any referenced design documents. Mark tasks complete only after implementation and testing.

| Phase | File | Development days |
|---|---|---:|
| 0 | [Local setup](phases/phase-00-setup.md) | 1 |
| 1 | [Candidate profile](phases/phase-01-profile.md) | 2–3 |
| 2 | [Job discovery](phases/phase-02-discovery.md) | 3–5 |
| 3 | [Eligibility and matching](phases/phase-03-matching.md) | 4–6 |
| 4 | [Manual application review and tracker](phases/phase-04-adapter.md) | 10–18 |
| 5 | [AI and form memory](phases/phase-05-ai-memory.md) | 7–12 |
| 6 | [Local human assistance](phases/phase-06-assistance.md) | 5–9 |
| 7 | [Submission and tracking](phases/phase-07-submission.md) | 8–14 |
| D | [Personal dogfooding](phases/dogfooding.md) | 2–4 calendar weeks |
| 8 | [Multi-user app and notifications](phases/phase-08-web-app.md) | 15–25 |
| 9 | [Security and infrastructure](phases/phase-09-security.md) | 8–15 |
| 10 | [Pre-beta integrations](phases/phase-10-integrations.md) | 15–30 |
| 11 | [Free beta and analytics](phases/phase-11-beta.md) | 10–20 plus observation |
| 12 | [Payments and support](phases/phase-12-payments.md) | 10–18 |
| 13 | [Platform expansion](phases/phase-13-expansion.md) | 20–40 |
| 14 | [Advanced AI](phases/phase-14-advanced-ai.md) | Ongoing |

The first usable version requires approximately 10–15 productive development days at five days per week. Estimates include basic testing and early labeling; larger evaluations and external approvals may extend later phases. Targets are proposed acceptance criteria, not measured results. External platform access, legal requirements and vendor approvals are unverified dependencies.

## Architecture by stage

- Personal finder: Python, Streamlit, SQLite, local private files, manual refresh and an optional operating-system scheduler. Start with a manually confirmed profile and deterministic filters. No AI, Redis, Celery, Docker, cloud server or login is required.
- Personal automation: add Playwright, a durable SQLite task table, one local worker and optional Gemini calls for unknown fields. No remote browser streaming.
- Multi-user product: migrate to Next.js/TypeScript, FastAPI, PostgreSQL, private object storage and Redis/Celery when workload warrants it. Preserve profile and answer data during migration. Introduce Resend and optional WhatsApp/SMS in Phase 8; Razorpay after beta.

## Golden rules

- Use confirmed candidate facts; abstain when information is missing.
- Fit hints are advisory. Automatic submissions require a complete confirmed form, matching hard filters and an available daily slot.
- Never fabricate qualifications, bypass security challenges or complete assessments for candidates.
- Never send fake applications to employers; never blindly retry ambiguous submissions.
- Prevent duplicates; require evidence before marking a submission confirmed.
- Use only permitted sources and automation methods; disable unverified routes.
- Keep data private, back it up and test restoration. Do not commit personal data or secrets.
- Measure accuracy, coverage, cost, failed attempts and time saved before expanding or charging.
- Complete each dependent gate before moving on; long-running observation can overlap independent work.

## Documentation

`docs/ROADMAP.md` is the single authoritative index. Detailed phases live in `docs/phases/`. Link this index from the root README; do not duplicate it in the root.

Create only as needed: `docs/ARCHITECTURE.md`, `docs/PLATFORM_PERMISSIONS.md`, `docs/TESTING.md`, `docs/SECURITY.md`, `docs/DOGFOODING.md`, `docs/COSTS.md`. Keep task-specific notes in the relevant file.

## Revised Phase 4 scope

Home shows daily progress and opens pending items directly. Jobs includes search, filters, manual links and companies. Needs my help collects questions and reviews. Applications holds the tracker and CSV export. Profile holds contact details, answers, preferences, résumé and backups. Settings controls Auto-submit, which defaults to off.

Phase 4 supports manual tracking and three application stages for hosted Greenhouse and Lever forms. The first stage prepares a local preview. The second submits a reviewed form once after approval. The third runs in the background while the app is running when the candidate enables Auto-submit. Scheduling with the server stopped and additional hiring platforms remain deferred. Extraction accuracy remains an open Phase 3 limitation.
