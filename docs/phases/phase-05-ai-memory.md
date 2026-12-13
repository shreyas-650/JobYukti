# Phase 5 — AI, form memory and cost limits

**Estimate:** 7–12 days  
**Goal:** Resolve unfamiliar fields accurately with low AI usage.

### Confirmed answer reuse

- [x] Reuse equivalent wording for office availability, full-time work, graduation year, start windows and education options. Use confirmed, unexpired evidence. Leave conflicting answers and ambiguous choices blank.
- [x] Verified the HackerRank AI Researcher Intern preview with three additional answers and their sources. Joining window, Bengaluru office availability and bachelor's status were selected. The two neural network questions, hands-on ML duration and public evidence checklist require direct answers. Auto-submit was off.

Coverage is limited to supported meanings and exact answers. The broader accuracy benchmark and AI budget work remain open.

- [x] Verified Home opens the selected application in Needs my help. Confirming answers in a test profile saved the entered answer and left the other question blank.
- [x] Verified local Greenhouse and Lever forms with grouped checkboxes, radio buttons, dropdowns and multiple selections. Saved choices require the same question and choices. Sensitive questions stay on the employer form. Unconfirmed or 90-day-old experience answers require confirmation.
- [x] Checked 120 field cases with 27 correct fills and 93 intentional blanks. Replayed 34 saved fields from three employers locally with 28 verified fills and six blanks. Neither set produced a wrong fill or a failed fill.

The live checks covered reading the HackerRank and Enterpret controls. The browser was offline for the selected experience range and portfolio readbacks. Older previews may need Prepare again to retrieve the original question and options. The employer's final validation and submission remain untested. No AI was used for form matching.
- [x] Checked all six pages against the existing local data. Auto-submit was off and the JSON files matched before and after navigation.
- [x] Fix 2D checks the section, question and choices for sensitive topics before using saved answers. Required personal questions need a direct answer on the employer form. Optional ones can stay blank. The browser tests also cover ambiguous labels, help text, validation messages and invalidating unsafe previews.
- [x] Read Glean, Neuron 7, YugabyteDB and Acceldata forms, then disconnected before filling fictional contact details. Verified 26 correct fills, 33 intentional blanks, zero wrong fills and zero failed fields. All 22 previously filled fields in the HackerRank and Enterpret drafts still matched locally.

The saved fields showed no sensitive answers reused. Some older previews lack the original section headings, so those headings can only be checked when the form is reopened. No employer received a submission.

- [ ] Resolve fields in order: deterministic mappings, confirmed facts, confirmed contextual answers, relevant fact retrieval, AI, then human assistance.
- [ ] Optionally add local resume text extraction and AI structured extraction with review if manual entry is becoming a bottleneck.
- [ ] Send only relevant facts and compact field descriptors (label, type, options, required and constraints). Batch compatible questions; validate JSON, schema, options and factual claims.
- [ ] Treat job/form content as untrusted; protect prompts against injection. AI must never authorize submission or invent personal claims.
- [ ] Store versioned form fingerprints including field types, options, constraints and page structure. Invalidate mappings when forms change; keep candidate answers separate from shared form metadata.
- [ ] Store prompts in `prompts/` with version, model, schema, regression tests and rollback.
- [ ] Set a configurable default of two AI calls per application including retries; enforce token and monetary limits plus per-user daily/monthly budgets across resume extraction, matching and applications.
- [ ] Reserve and reconcile budgets transactionally, record usage and cost without logging sensitive raw facts, and pause on budget exhaustion.
- [ ] Test 30–50 representative screening questions, tracking accuracy alongside abstention/assistance rate. Benchmark Gemini or alternatives before changing models.

**Done when:** Initial factual answer accuracy is at least 95% on automatically answered test questions, no fabricated qualifications appear in regressions, supported repeat forms need zero AI calls, and budget and prompt rollback tests pass. Expand the evaluation dataset before beta rather than delaying personal use.
