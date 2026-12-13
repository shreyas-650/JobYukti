# Phase 0 — Lightweight local setup

**Estimate:** 1 development day  
**Goal:** Start the personal job finder without unnecessary infrastructure.

- [x] Create the JobYukti repository, Python virtual environment and dependency file.
- [x] Use Streamlit for the local UI and SQLite for durable storage; organize modules for profile, discovery, matching and tests.
- [x] Bind the application to localhost; keep resumes, database and exports in a private ignored data directory.
- [x] Configure `.env.example`, `.gitignore`, basic logging and pytest. Do not commit personal data, tokens or credentials.
- [x] Add a minimal source-permissions register in `docs/PLATFORM_PERMISSIONS.md`; distinguish discovery, assisted filling and automated submission.
- [x] Exclude unauthorized LinkedIn, Naukri, Indeed and Foundit automation.
- [x] Link `docs/ROADMAP.md` from the root README.
- [x] Record name/domain/trademark verification as a pre-public-launch task; do not let it delay local use.

Defer Docker, Redis, Celery, FastAPI, Next.js, PostgreSQL, cloud storage, staging, production and public registration until needed. Do not build payment or notification integrations now.

**Done when:** One command starts the local UI, the SQLite database initializes, a smoke test passes, and the private data directory and secrets are excluded from Git.

## Pre-launch follow-up

Before public launch, verify the JobYukti name, domain availability and trademark status. These checks are pending and do not block local use.

## Verification

Completed on 2026-12-11 with Python 3.14.7 on Windows.

- The documented start command bound Streamlit to `127.0.0.1:8501`. The home page and health endpoint both returned HTTP 200.
- Opening the app initialized the private SQLite file. All three tests passed, covering concurrent initialization and a SQLite backup round trip, preservation of an invalid existing file, and the home screen on first visit and rerun.
- Git ignore checks covered the database, resumes, exports, environment files, Streamlit secrets, and virtual environment. The example environment file remains visible to Git.
- Dependency validation passed. No Phase 0 blockers remain.
