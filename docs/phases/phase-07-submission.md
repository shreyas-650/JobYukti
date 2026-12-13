# Phase 7 — Authorized submission and reliable tracking

**Estimate:** 8–14 days  
**Goal:** Prove outcomes and prevent duplicates before enabling any real automation.

- [ ] Store durable states: Queued, Filling, Awaiting User, Ready, Submitting, Submitted, Failed, Uncertain, Blocked, Cancelled, Expired, Skipped. Record state changes and timestamps.
- [ ] Enforce unique candidate/job identity, task idempotency, a single local worker and crash-safe task claims. Recheck job availability, eligibility, permission, user approval and required fields before submission.
- [ ] Capture confirmation text, IDs, timestamps and minimized screenshots privately. Treat ambiguous outcomes as Uncertain; never retry without verifying non-submission.
- [ ] Add daily limits, pause-all, manual external application records and backup of tracking data. Keep individual approval as the personal default.
- [ ] Detect CAPTCHA, Cloudflare challenges, 403/429, IP restrictions and verification requirements. Stop/pause, respect retry instructions and disable unhealthy adapters; never bypass controls, spoof fingerprints or rotate proxies to evade blocks.
- [ ] Test crash recovery, timeouts before/after submit, concurrent duplicate tasks and receipt handling on the mock board.
- [ ] External testing plan: seek a consenting employer, authorized vendor sandbox, ATS partner or employer-owned test posting with permission. Do not assume access is available.
- [ ] If permitted, test real submissions only for genuine opportunities the developer wants with their own identity and approval. Never submit fake applications to real employers for testing.

**Done when:** At least 30 controlled mock submission scenarios are exercised, zero duplicates occur in retry/concurrency tests, all confirmed tests have evidence, ambiguous attempts remain uncertain, and access restrictions pause safely. Target median local supported execution under 90 seconds. External automated submission remains disabled until permission and real integration behavior are validated; use manual or permitted assisted workflows otherwise.
