# Phase 4 — Manual application review and tracking

The candidate selects a posting, compares the source text with confirmed profile answers, edits a cover note locally and applies on the employer page. Fit hints are advisory.

- [x] Browse with deterministic filters for India, early-career titles or levels, the 2027 cohort and explicit institution restrictions.
- [x] Record Applied, Skipped or Saved by company and role. Track the deadline, applied date, follow-up date and notes.
- [x] Filter and sort the tracker and download its visible rows as CSV.
- [x] Verify the complete review and manual recording workflow in a browser on a private copy.

The original Phase 3 accuracy limits still apply. Fit hints do not authorize an application.

Verified on 12 December 2026. All 173 tests passed. Playwright selected a Drivetrain posting, checked a requirement, its quote and answer display, edited the note, recorded the application and verified the tracker CSV on a private copy. A separate read-only browser check verified the running app with the saved data. Older manual application records have no recorded application date.

## Staged applications

In My profile → About me, confirm the contact details you want to share. My resume supplies the attached file. In Application questions, save the exact question and select the confirmation checkbox. Older screening answers need explicit confirmation before use on a form.

1. Choose **Prepare application** in Find jobs. Inspect the screenshot and field sources in **Ready to review**. Confirm missing answers in My profile and choose **Prepare again**.
2. **Approve** reopens the same posting, fills and compares it again, reserves a daily slot, then submits once. **Skip** records your decision. A visible receipt and a successful submission response are required to mark Applied. A crash or ambiguous receipt after reservation leaves an entry for manual checking.
3. **Auto-submit** starts off. When enabled, the app processes saved jobs in the background while its server is running. Open JobYukti once after restarting the server to resume the worker. The daily limit is ten in India time across approvals and auto-mode. Recorded manual applications dated today also use a slot.

Supported layouts use hosted application pages with recognized fields and a verifiable receipt. CAPTCHAs, login screens, unrecognized controls and uploads that need a separate network transfer require manual input. Local previews and receipts are in data/application-proofs. Compatibility with live employer submissions remains unverified.

Verified on 12 December 2026 with 188 passing tests.

- [x] Greenhouse and Lever mock forms produced a screenshot and per-field sources before any submission.
- [x] The approval flow saved a confirmed receipt. Concurrent approvals sent one application. An unclear receipt prevented another attempt.
- [x] The automatic queue respected the switch, hard filters and daily reservation limit. Jobs outside the filters went to review.
- [x] The restarted app displayed the finder and review screen with automatic submission disabled. The saved profile, listings and application journal matched their earlier file fingerprints.

## Assisted submission

- [x] **Fill for me, I'll submit** opens a visible employer window. The candidate handles verification and clicks Submit. A recognized receipt saves a screenshot. An uncertain outcome asks the candidate to confirm or dismiss the record.
- [x] The review menu shows the current reason and offers **I applied manually** and **Skip**. Background verification widgets stay active. Hidden frames and empty containers no longer count as visible challenges.
- [x] Four live previews were inspected without submitting. The three Greenhouse forms accepted first name and résumé selection. Lever requested a separate transfer after file selection. Check the attachment on the employer page before submitting.

Live receipts remain unverified. Receipt and window-close scenarios use intercepted local mock responses. An assisted window reserves a daily slot before it opens and an uncertain attempt prevents automatic resubmission.

### Contact details

- [x] Review saved contact values together in **My profile → About me → Contact details for applications**. Enter the country, check the values and click **Confirm and save contact details**. Blank fields keep their previous state.
- [x] Verified that confirmation in a private profile fills first name, last name, email, phone and the country dropdown on a mock Greenhouse form. Hidden dropdown validation inputs no longer appear as separate questions.
- [x] Verified the running app displays the existing contact values without confirming them. Earlier previews show the values used at preparation time. Refresh an unsent form with **Prepare again**.
- [x] Verified the live HackerRank AI Researcher Intern preview after contact confirmation. First name, last name, email and phone persisted. Choosing India displayed +91. Greenhouse accepted the signed résumé transfer and displayed the filename. Six screening dropdowns and one public evidence checklist still need answers. No application was submitted.

Hosted résumé uploads are limited to the observed Greenhouse storage destination and the selected résumé bytes. Other destinations require review. The preview session closes after capture, so a new employer window must attach the file again.
