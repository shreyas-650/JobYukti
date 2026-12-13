# Phase 6 — Local human assistance

**Estimate:** 5–9 days  
**Goal:** Handle missing information and verification in a visible local browser.

- [ ] Use a headed Playwright browser for human-assisted tasks; keep the user's local session available while paused.
- [ ] Pause for CAPTCHA, verification codes, assessments, unknown facts, sensitive declarations and unsupported controls.
- [ ] Show application preview, required actions and edit/approve/reject/cancel controls in the local UI.
- [ ] Allow the candidate to interact directly with the visible browser where permitted, then resume after explicit confirmation.
- [ ] Require candidates to complete assessments themselves. Never bypass access controls or persist verification codes.
- [ ] Save only reusable confirmed answers with their context and expiry. Handle expired sessions safely.
- [ ] Add in-app pause alerts, pause-all and cancellation controls.
- [ ] Back up new profile facts and answers using Phase 1's backup workflow.

Defer Resend, WhatsApp, SMS and remote browser streaming until Phase 8 or later. The personal MVP needs no cloud handoff.

**Done when:** At least 10 representative pause/resume scenarios are tested, user input resumes a supported task without losing necessary progress, cancellation prevents submission, and codes never appear in persistent storage or logs.
