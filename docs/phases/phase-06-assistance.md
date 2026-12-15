# Phase 6 — Local human assistance

**Estimate:** 5–9 days  
**Goal:** Handle missing information and verification in a visible local browser.

- [x] Use a headed Playwright browser for human-assisted tasks; keep the user's local session available while paused.
- [x] Pause for CAPTCHA, verification codes, assessments, unknown facts, sensitive declarations and unsupported controls.
- [x] Show application preview, required actions and edit/approve/reject/cancel controls in the local UI.
- [x] Allow the candidate to interact directly with the visible browser where permitted, then resume after explicit confirmation.
- [x] Require candidates to complete assessments themselves. Never bypass access controls or persist verification codes.
- [x] Save only reusable confirmed answers with their context and expiry. Handle expired sessions safely.
- [x] Add in-app pause alerts, pause-all and cancellation controls.
- [x] Back up new profile facts and answers using Phase 1's backup workflow.

Defer Resend, WhatsApp, SMS and remote browser streaming until Phase 8 or later. The personal MVP needs no cloud handoff.

### Checks on 14 December 2026

- All 537 tests passed on isolated copies. Mock scenarios included login, CAPTCHA, codes, assessments, sensitive declarations, missing answers, unsupported widgets, cancellation, pausing all windows, closed and expired sessions, restarts and unclear attempts. A separate test restarted Streamlit while a form was paused. After the suite, a visible offline browser retained an edit through pause and Continue. Cancel, Reopen and closing the window left the job unapplied. All 115 original saved files matched the backup byte for byte.

- Open a supported job with **Apply**. Use **Fill application** or **Open with my help** to work in the company window. Enter private information only there. **Continue** checks the open page. It fills a newly revealed, untouched application after a sign-in or verification step. It does not refresh a form that you edited.
- **Pause all** keeps the windows paused across visits. **Allow Continue** makes per-window controls available again. Each window needs its own **Continue**. **Cancel** stops assistance and closes that window. No control here submits the application.
- After a closed window, expired session or app restart, **Reopen** starts a fresh check with confirmed details. Employer edits might be lost. An unresolved submission takes priority over reopening. Check the employer's response before answering **Did you apply?**
- Session records contain a hashed job key, random identifiers and status only. New preview and receipt images are local summaries. The app does not capture the employer page. Existing files were left unchanged.
- The local audit found no password, code or assessment answer markers in the saved profile, application records, profile backups or exported review. A local text search found no matching markers across 25 distinct historical images. This cannot rule out unlabelled secrets or text the search could not read.

**Limits.** Tests use local employer forms. Real sign-in services, verification challenges, assessments and final delivery remain unverified. Custom or unreadable controls may require the company website. No AI, cloud handoff or automatic sending is required.

**Done when:** At least 10 representative pause/resume scenarios are tested, user input resumes a supported task without losing necessary progress, cancellation prevents submission, and codes never appear in persistent storage or logs.
