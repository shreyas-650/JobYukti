# Phase 13 — Indian and global hiring-platform expansion

**Estimate:** 20–40 days for an initial expansion cycle  
**Goal:** Expand relevant coverage without sacrificing safety or reliability.

- [ ] Revisit priority Indian platforms: Darwinbox, Keka, Zoho Recruit, Freshteam. Add authorized integrations only; use discovery-only or assisted/manual options where automation is unavailable.
- [ ] Evaluate SmartRecruiters, Workable, Workday, SAP SuccessFactors, Oracle Recruiting, iCIMS and company-specific portals based on demand and permission.
- [ ] Add permitted JobPosting structured-data discovery, licensed aggregators, employer partnerships and user-submitted official links. Expand toward 500 verified companies if role/location coverage warrants it; remove inactive or unauthorized sources.
- [ ] Support employer-specific sessions where permitted, encrypted per user, with disconnect/expiry and human verification. Never share sessions or bypass controls.
- [ ] Version and regression-test adapters, monitor changed forms and automatically disable unhealthy integrations. Every new adapter must meet Phase 10 tests and Phase 7 safety gates.
- [ ] Scale worker pools using measured resource/queue demand, per-platform concurrency and per-user browser-minute budgets. Compare self-hosted and managed browsers; monitor bandwidth and cost.
- [ ] Consider secure remote browser streaming only if simpler assistance causes substantial abandonment; treat it as a separate 15–30 day project and test authorization, isolation, expiry, reconnect and mobile compatibility.

**Done when:** All four Indian platforms have documented decisions, enabled adapters meet established reliability targets, unsupported platforms have manual alternatives, registry growth improves meaningful coverage, and measured infrastructure costs remain within budget.
