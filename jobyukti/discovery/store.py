"""Atomic local job snapshots and manual entries. Run as a module to refresh."""

import hashlib
import json
from datetime import datetime, timezone
from http.client import HTTPException
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from jobyukti.discovery.companies import COMPANIES
from jobyukti.discovery.feeds import RateLimit, fetch, web_link
from jobyukti.storage import DATA_DIR, file_lock


def read(data_dir, board):
    path = data_dir / "discovery" / (board + ".json")
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return {"jobs": {}, "last_success": None, "error": None, "retry_at": 0}


def write(directory, board, state):
    with TemporaryDirectory(dir=directory) as tmp:
        pending = Path(tmp) / "new.json"
        pending.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        pending.replace(directory / (board + ".json"))


def refresh(data_dir, company, fetch_jobs=fetch):
    if not company.board:
        raise ValueError("Use the official careers page for this company.")
    directory = data_dir / "discovery"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with file_lock(directory / (company.board + ".lock")):
        state = read(data_dir, company.board)
        now = datetime.now(timezone.utc)
        if state["retry_at"] > now.timestamp():
            return state
        checked = now.isoformat(timespec="seconds")
        state["last_attempt"] = checked
        try:
            listed = fetch_jobs(company)
        except (ValueError, KeyError, TypeError, AttributeError, OSError, HTTPException) as error:
            state["error"] = str(error) or "Could not read job list."
            if isinstance(error, RateLimit):
                state["retry_at"] = now.timestamp() + error.seconds
        else:
            jobs = state["jobs"]
            for key, job in listed.items():
                jobs[key] = dict(job, description=jobs.get(key, job)["description"], last_checked=checked, status="Open", misses=0)
            for key in jobs.keys() - listed.keys():
                job = jobs[key]
                job["misses"] += 1
                job["status"] = "Closed" if job["misses"] >= 2 else "Needs recheck"
                job["last_checked"] = checked
            state.update(last_success=checked, error=None, retry_at=0)
        write(directory, company.board, state)
        return state


def save_manual(data_dir, employer, title, url, *, posting_id="", requisition_id="",
                description="", location="", job_type="", posted=None):
    employer, title, posting_id = employer.strip(), title.strip(), posting_id.strip()
    if not employer or not title:
        raise ValueError("Enter a company and a job title.")
    parts = urlsplit(web_link(url.strip()))
    url = urlunsplit(("https", parts.netloc.lower(), parts.path, parts.query, ""))
    directory = data_dir / "discovery"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with file_lock(directory / "manual.lock"):
        state = read(data_dir, "manual")
        jobs = state["jobs"]
        key = hashlib.sha256((employer.casefold() + "\n" + (posting_id or url)).encode()).hexdigest()
        for saved_key, job in jobs.items():
            if job["employer"].casefold() == employer.casefold() and (
                    job["url"] == url or (posting_id and job["posting_id"] == posting_id)):
                key = saved_key
                posting_id = posting_id or job["posting_id"]
                break
        jobs[key] = dict(employer=employer, source="Manual", posting_id=posting_id, source_id=None,
                         requisition_id=requisition_id, title=title, description=description,
                         location=location, type=job_type, url=url, posted=posted,
                         last_checked=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         status="Manually checked", misses=0)
        write(directory, "manual", state)
        return key


def search(jobs, query):
    words = query.casefold().split()
    searchable = ("title", "employer", "location", "description", "type")
    matches = []
    for job in jobs:
        text = " ".join(str(job[field] or "") for field in searchable).casefold()
        if all(word in text for word in words):
            matches.append(job)
    return matches


if __name__ == "__main__":
    failed = False
    for company in COMPANIES:
        if company.board:
            state = refresh(DATA_DIR, company)
            print(company.name, state["error"] or f'{len(state["jobs"])} saved')
            failed |= bool(state["error"])
    raise SystemExit(int(failed))
