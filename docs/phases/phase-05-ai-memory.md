# Phase 5 — AI, form memory and cost limits

**Estimate:** 7–12 days  
**Goal:** Resolve unfamiliar fields accurately with low AI usage.

### Confirmed details and simpler applying, 14 December 2026

- [x] Tested confirmation of employer, title, employment status and notice period. Optional pay requires matching role, pay type, currency and period. Changing details expire after 90 days. Unconfirmed answers stay blank.
- [x] Tested overall experience ranges and personal portfolio wording separately from skill experience and employer links. Tested college, degree and branch choices with unique, conflicting and absent matches. Kept signatures manual.
- [x] Compared the original backup with the revised matcher on the same 12 new international forms. The six Greenhouse and six Lever roles covered nine internships and three graduate or early-career openings. Tested on offline browser copies using a copy of the saved profile. Simulated city suggestions and file transfers. No application was sent.
- [x] Across 287 questions, 117 had a known answer. The original assisted fill matched 95 (81.2%) and put a name into one signature box. The revised preview matched 107 (91.5%) with zero wrong fills. Required questions needing user attention fell from 125 to 113. A wrongly filled signature counts as needing attention. The employer lists lacked eight matching college options and two matching branches. The 95% fill target remains open. These figures measure filling and do not determine job eligibility.

- [x] Tested the automatic website check and preview update in a running browser on a temporary profile with a local employer form. Confirmed that the reviewed details reached the filled form, the send control remained disabled without approval and opening the form did not mark it applied. The app has no background submission worker. The legacy queue cannot send applications either.

- [x] All 513 tests passed on temporary copies. Checked the running Home and Profile pages on port 8508 without saving. All 115 saved files matched the backup byte for byte.

Employer-side acceptance, final validation and receipts remain unverified. Keep sensitive answers manual. The remaining AI and budget work below is deferred.

### Confirmed answer reuse

- [x] Reuse equivalent wording for office availability, full-time work, graduation year, start windows and education options. Use confirmed, unexpired evidence. Leave conflicting answers and ambiguous choices blank.
- [x] Verified the HackerRank AI Researcher Intern preview with three additional answers and their sources. Joining window, Bengaluru office availability and bachelor's status were selected. The two neural network questions, hands-on ML duration and public evidence checklist require direct answers. Auto-submit was off.

Coverage is limited to supported meanings and exact answers. The broader accuracy benchmark and AI budget work remain open.

- [x] Verified Home opens the selected application in Needs my help. Confirming answers in a test profile saved the entered answer and left the other question blank.
- [x] Verified local Greenhouse and Lever forms with grouped checkboxes, radio buttons, dropdowns and multiple selections. Saved choices require the same question and choices. Sensitive questions stay on the employer form. Unconfirmed or 90-day-old experience answers require confirmation.
- [x] Checked 120 field cases with 27 correct fills and 93 intentional blanks. Replayed 34 saved fields from three employers locally with 28 verified fills and six blanks. Neither set produced a wrong fill or a failed fill.

The live checks covered reading the HackerRank and Enterpret controls. The browser was offline for the selected experience range and portfolio readbacks. The employer's final validation and submission remain untested. No AI was used for form matching.
- [x] Checked all six pages against the existing local data. Auto-submit was off and the JSON files matched before and after navigation.
- [x] Fix 2D checks the section, question and choices for sensitive topics before using saved answers. Required personal questions need a direct answer on the employer form. Optional ones can stay blank. The browser tests also cover ambiguous labels, help text, validation messages and invalidating unsafe previews.
- [x] Read Glean, Neuron 7, YugabyteDB and Acceldata forms, then disconnected before filling fictional contact details. Verified 26 correct fills, 33 intentional blanks, zero wrong fills and zero failed fields. All 22 previously filled fields in the HackerRank and Enterpret drafts still matched locally.

The saved fields showed no sensitive answers reused. Some older previews lack the original section headings, so those headings can only be checked when the form is reopened. No employer received a submission.

### Fix 3 — checking the employer website

- [x] Check the selected job before offering autofill. Tested direct, linked and embedded forms, other companies and job IDs, closed jobs, network failures and retry. The website check reads the form without entering profile details. The original company link remains available.
- [x] Tested manual reports, daily counts, duplicate prevention, Skip and Undo on temporary records. Undo restores the prior status, including any unresolved attempt. Existing receipts and older records have no new undo history.
- [x] Checked HackerRank, Enterpret and CLO Virtual Fashion with read-only requests. The selected TrueFoundry and Stripe pages offered manual tracking. Verified the buttons for TrueFoundry and HackerRank on port 8508.

The check can miss forms that appear only after signing in, clicking through another page or interacting with an unfamiliar widget. Live checks covered reading only. Embedded forms, failure handling and application decisions were tested locally. The review screen now checks the selected form automatically.

- [x] Fix 4. Verified work preferences, explicit confirmation, 90-day checks and expired dates. A change in city, schedule, joining date or duration requires a separate answer. All 457 tests passed on temporary copies.

- [x] Fix 5. Verified simpler labels and filters, status names in the tracker and error details hidden by default. All 459 tests passed on temporary copies.

- [x] Fix 6. Apply checks the website and prepares a draft only. Verified saving missing answers, updating the preview, manual handoff, and a separate explicit confirmation for the optional send control. All 461 tests passed on temporary copies.

- [x] Fix 7. All 477 tests passed on temporary copies. Exercised the guided flow with four local employer examples and a manual-only website. Verified duration choices with explicit units and kept ambiguous or mismatched options blank. Read-only checks found five supported forms and two manual-only pages. Four live forms were disconnected before filling test contacts. Verified 22 values without uploading a resume or submitting. Employer receipt and final server validation remain untested on real sites.

- [x] Verified optional cover letters with file and text controls. The letter stays with one posting and changes require a new preview. Tested a file in the running review screen on a temporary copy. Enterpret's loaded form retained both formats in separate checks with simulated uploads.
- [x] Verified graduation year, a portfolio or GitHub link and an unqualified start date against the saved CLO preview. Current company and both consent questions remained blank. Checked optional choices on local forms. Lever’s separate resume reader stayed blocked while the browser checked the attached file.
- [x] Verified that a Greenhouse feed and matching job ID led to the ten-field TrueFoundry form behind a custom careers page. Tested rejection of mismatched boards and posting IDs.

Employer file storage, final validation and receipts were not tested. No real application was sent.

- [x] Browser audit on 14 December 2026 used a temporary copy of saved data and local replays of Enterpret, CLO Virtual Fashion, TrueFoundry and Sumo Logic forms. Checked Apply, review, manual handoff and the tracker export. Verified Enterpret without a letter, with a file, a same-name replacement, typed text and after removal. Checked that missing content and invalid formats stop the edit and that a new draft cannot use the old approval. Verified persistence across refresh and restart.
- [x] Reproduced Lever clearing a typed city on blur. Checked both providers using simulated suggestions and checked the selected value after moving to other fields. Verified 12 confirmed matches on CLO and 11 on Sumo Logic. Matched TrueFoundry's board and posting ID to the Frontend Intern form.

The city providers and file transfers were simulated to keep applicant details local. Real suggestions may differ. If there is no clear match, choose the city on the employer form. File checks catch empty files, mismatched headers and a copy of the saved resume. They cannot verify document contents or employer acceptance.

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
