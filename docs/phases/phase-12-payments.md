# Phase 12 — INR payments, GST and support

**Estimate:** 10–18 days  
**Goal:** Monetize only after Phase 11 validates reliability and costs.

- [ ] Use Razorpay for INR subscriptions. Validate provider eligibility and current requirements.
- [ ] Set configurable plans based on beta costs, usage, willingness to pay, support, applicable taxes and payment fees. Illustrative hypotheses only: Free ₹0/5 confirmations, Starter ₹199/30, Pro ₹399/100, Premium ₹699/200 monthly. Do not publish unvalidated prices.
- [ ] Enforce backend allowances and plan-specific AI limits; maintain transactional credit ledger. Reserve before processing, settle confirmed submissions under published policy, release non-billable failures and reconcile uncertainty without billing it as confirmed.
- [ ] Verify webhook signatures, make event processing idempotent, handle delayed/out-of-order events, reconcile gateway records and test concurrent reservations.
- [ ] Support renewals, plan changes, cancellation, failed payments and billing history.
- [ ] Obtain qualified accounting advice on applicable GST registration and invoices. Configure tax rates, show tax-inclusive/exclusive prices, support required supplier/customer/GSTIN fields, unique invoice numbers, downloadable receipts/invoices and applicable credit notes.
- [ ] Publish support, cancellation, refund and grievance policies; create support email and ticket tracking. Target initial response within one business day. Handle duplicate/incorrect payments and eligible refunds; track, notify and reconcile credits/invoices.

**Done when:** 30–50 billing scenarios tested, duplicate webhooks never add credits twice, concurrent tasks cannot exceed credits, invoice/refund/cancellation tests pass, uncertain results are not billed as confirmed, and applicable accounting/consumer requirements and sustainable margins are reviewed.
