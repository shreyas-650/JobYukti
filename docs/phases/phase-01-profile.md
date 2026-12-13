# Phase 1 — Personal candidate profile and backups

**Estimate:** 2–3 days  
**Goal:** Quickly create a confirmed profile for matching jobs, not a full resume parser.

- [x] Enter the developer's own profile manually: role preferences, degree/branch, graduation year, skills, experience, locations, internship duration, availability, academic criteria, stipend/salary and work authorization as relevant.
- [x] Store facts, source, confirmation status/date and expiry where relevant.
- [x] Allow profile and preference editing, excluded employers and an initial screening-answer bank.
- [x] Optionally attach a resume locally; local PDF/DOCX text extraction is optional if it saves time. Defer AI-based extraction until Phase 5.
- [x] Keep facts separate from preferences; missing facts stay unknown. Never treat unconfirmed extraction as verified.
- [x] Add profile and answer-bank JSON export/import and a consistent SQLite backup (e.g., SQLite backup API).
- [x] Store timestamped backups outside the active data directory, protect them with restricted access and encryption when copied off-device. Do not use Git as a backup.
- [x] Back up after meaningful changes and before schema upgrades; test restoration into a separate database. Add a local reminder or scheduled backup if useful.

**Done when:** The developer can create, edit and reuse a complete profile, all matching facts are confirmed, and a backup restores the profile, answers and preferences without data loss.

Do not spend this phase labeling 20 resumes or optimizing extraction accuracy. The profile is usable through manual confirmation.

## Verification — 2026-12-11

The local editor supports every listed manual field. A synthetic profile with all matching facts confirmed passed JSON round-trip and backup restoration. The tests also covered expired, unknown and unconfirmed facts, UI editing and reopening, employer exclusions, screening answers, resume attachment, invalid imports, stale saves and backup-write failure. Both the original and edited snapshots restored independently into fresh directories. The restored profile records and database contents matched the originals.

The 12 unit, integration and regression tests passed on Windows with SQLite statement authorization denied throughout the run. The backup API copied the database without a SQL query. Backup folders had protected Windows access rules, and backup files inherited restricted access. See the root README for the pre-upgrade snapshot command and encrypted off-device copy procedure. No off-device transfer or schema upgrade was performed.

The developer confirmed all four resume-derived matching facts on 2026-12-11. The saved profile and a separate restore of its backup matched, including preferences, answers and the attached resume. Unspecified details remain unknown.
