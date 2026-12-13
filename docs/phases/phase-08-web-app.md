# Phase 8 — Multi-user app, admin and notifications

**Estimate:** 15–25 days, excluding external approvals and optional streaming  
**Goal:** Productize the validated local tool.

- [ ] Introduce Next.js, TypeScript and Tailwind; FastAPI, PostgreSQL/SQLAlchemy/Alembic, private S3-compatible storage; Redis/Celery when concurrency justifies a queue. Migrate SQLite profile, answers, history and IDs; test backup and restoration before migration.
- [ ] Implement registration, email verification, login/logout, password reset, secure sessions, rate limits and resource-level authorization.
- [ ] Build mobile-responsive onboarding, profile/answer editing, job review, preferences, approval and explicit opt-in auto mode, saved jobs, history/evidence, assistance, usage and pause/cancel controls. Test at 360/390/768 px and desktop.
- [ ] Admin panel: role-based access, support tickets, company/source approval, suspicious/uncertain review, worker health, adapter on/off, global stop, budgets and audit logs. No silent impersonation or approval on behalf of users.
- [ ] Introduce staging and production configurations, HTTPS, CI/CD, environment-specific secrets, private files and health checks. Keep public access closed until Phase 9 passes.
- [ ] **Email:** configure Resend, verified domain, SPF/DKIM/DMARC, verification/reset and pause-alert templates, bounce handling and deduplication.
- [ ] **WhatsApp/SMS:** start optional Meta business onboarding and required verification/template approvals; evaluate compliant Indian SMS providers. Obtain opt-in, use secure dashboard links, minimize content, support opt-out and rate limits. Email/in-app alerts are the fallback and external approvals do not block beta.
- [ ] Cloud assistance: securely collect missing answers and resume where possible; otherwise link to the official employer page for manual completion and recording. Remote interactive browser streaming remains optional (allow another 15–30 development days if justified, including isolation, auth, expiry, input, reconnect and mobile tests).

**Done when:** Five internal users complete onboarding, cross-user access tests pass, dashboard works on mobile/desktop, admins can disable adapters and audit privileged actions, email alerts work, basic cloud assistance works without streaming, and staging rollback is tested.
