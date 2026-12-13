# Phase 9 — Security, privacy and infrastructure

**Estimate:** 8–15 days, excluding external legal review  
**Goal:** Make external beta safe and estimate hosting requirements.

- [ ] Maintain a threat model and data inventory. Enforce ownership, encryption in transit/at rest, short-lived file URLs, encrypted per-user sessions, admin MFA and least privilege.
- [ ] Protect against XSS, CSRF, SQL injection and SSRF; validate URLs, restrict worker egress/internal-network access, scan uploads and dependencies, run sandboxed workers, redact logs and rotate secrets.
- [ ] Publish terms, privacy and acceptable-use policies. Document permissions and consent/withdrawal; review applicable Indian DPDP requirements, retention, export, correction, deletion and third-party data handling before beta. Document backup expiry and lawful retention exceptions.
- [ ] Implement encrypted backups, restore tests, incident response and recovery procedures. Validate profile/answer exports and account deletion.
- [ ] Test notification privacy and opt-outs configured in Phase 8; no new messaging setup belongs here.
- [ ] Cloud browser sizing starting points: 2 vCPU/4 GB RAM for one concurrent test browser; 4 vCPU/8 GB for two initial beta sessions. Measure actual peak CPU/memory, browser minutes, idle/paused costs, orphan cleanup and cloud-IP restrictions. Keep workers isolated from API/database and scale only after testing.
- [ ] Configure concurrency limits, session expiry, network limits and infrastructure budget alerts.

Illustrative monthly small-beta budget (not current provider quotes): API/frontend ₹500–1,500; database/Redis ₹500–2,000; browser worker ₹2,000–5,000; storage/backups ₹100–500; email/monitoring ₹100–1,000. Total ₹3,200–10,000 before AI, WhatsApp/SMS, taxes, support and unexpected usage. Obtain quotes and measure capacity before purchasing.

**Done when:** No critical/high-risk launch blockers remain, isolation and backup restore tests pass, export/deletion work, resource limits are validated, operating budget is documented, and applicable legal and platform permissions have been reviewed.
