# Phase 11 — Monitoring, analytics and free beta

**Estimate:** 10–20 development days plus 3–4 calendar weeks of observation; allow extra evaluation time if needed.  
**Goal:** Validate value and costs before accepting payments.

- [ ] Expand evaluation sets to approximately 20 representative resumes (if extraction is enabled), 300 labeled jobs, 200 screening questions and 50 forms per automated adapter. Use synthetic/anonymized/consented data and separate evaluation from development where possible. Budget roughly 35–70 hours for larger labeling/review plus fixtures and regressions; do not assume this work is free.
- [ ] Track eligibility/answer accuracy, answer coverage and abstention, form success, confirmed/failed/blocked/uncertain outcomes, duplicates, queue time, browser time, user-help rate, AI tokens/costs, resource use, crashes, retries and adapter/notification health. Define denominators and report excluded cases separately.
- [ ] Track privacy-conscious funnel: visit → signup → verification → resume/profile confirmation → preferences → eligible job → authorization → first confirmed submission → return. Track subscription conversion only after launch. Do not send sensitive profile content to analytics providers.
- [ ] Start with 5–10 consenting users, expand toward 20–50, enforce free allowances and AI budgets, collect feedback and monitor support workload. Review uncertain submissions and fix common failures.
- [ ] Measure all attempt costs (including failures), browser compute, AI, storage, messaging, infrastructure and support. Divide total allocated cost by confirmed submissions; use actual utilization, taxes and fees to model sustainable plan margins.

Proposed commercial targets: 95% extraction accuracy if enabled, 95% mandatory eligibility accuracy, 98% factual auto-answer accuracy (with coverage reported), 95% supported filling success, median standard automated execution under 60 seconds excluding separately reported waiting/help, 90% confirmed supported automated attempts without unresolved intervention, under 2% uncertain attempts, zero known duplicates.

**Done when:** At least three weeks of beta, aim for 20 users and 100–300 genuine authorized attempts where suitable opportunities exist, critical issues resolved, zero known duplicates, demonstrated time savings, measured costs and viable subscription economics. Document coverage/recruitment gaps; continue testing if reliability or evidence is insufficient. Do not charge merely because the observation period ends.
