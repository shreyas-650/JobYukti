"""Read complete published-job lists from the registry's public APIs."""

from jobyukti.discovery.text import lever_text, posting_text

import json
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class RateLimit(ValueError):
    def __init__(self, header):
        try:
            seconds = int(header)
        except (ValueError, TypeError):
            try:
                seconds = (parsedate_to_datetime(header) - datetime.now(timezone.utc)).total_seconds()
            except (TypeError, ValueError, OverflowError):
                seconds = 60
        self.seconds = max(1, seconds)
        super().__init__("Source requested a pause before the next refresh.")


def request_json(url):
    for attempt in range(2):
        try:
            req = Request(url, headers={"Accept": "application/json", "User-Agent": "JobYukti/0.1"})
            with urlopen(req, timeout=15) as response:
                return json.load(response)
        except HTTPError as exc:
            if exc.code == 429:
                raise RateLimit(exc.headers.get("Retry-After")) from exc
            if exc.code not in (500, 502, 503, 504) or attempt:
                raise
            if exc.headers.get("Retry-After"):
                raise RateLimit(exc.headers["Retry-After"]) from exc
        except (URLError, TimeoutError, ConnectionError, HTTPException):
            if attempt:
                raise
        time.sleep(1)


def web_link(value):
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ValueError("Enter a full https link to the job.")
    return value


def plain(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", unescape(html or ""))).split())


def fetch(company, get=request_json):
    if company.ats == "Greenhouse" and company.board:
        payload = get(f"https://boards-api.greenhouse.io/v1/boards/{company.board}/jobs?content=true")
        rows = payload["jobs"]
        if not isinstance(rows, list) or payload["meta"]["total"] != len(rows):
            raise ValueError("Incomplete Greenhouse job list.")
        jobs = []
        for row in rows:
            jobs.append(dict(posting_id=row["id"], source_id=row.get("internal_job_id"),
                             requisition_id=row.get("requisition_id"), title=row["title"],
                             full_text=posting_text(row.get("content")), description=plain(row.get("content")), location=row["location"]["name"],
                             type=next((m["value"] for m in row.get("metadata") or []
                                        if m["name"].lower() == "employment type"), None),
                             url=row["absolute_url"], posted=row.get("first_published")))
    elif company.ats == "Lever" and company.board:
        jobs = []
        seen = set()
        while True:
            rows = get(f"https://api.lever.co/v0/postings/{company.board}?mode=json&limit=50&skip={len(jobs)}")
            if not isinstance(rows, list) or len(rows) > 50:
                raise ValueError("Invalid Lever page.")
            for row in rows:
                if row["id"] in seen:
                    raise ValueError("Lever pagination repeated a posting.")
                seen.add(row["id"])
                categories = row.get("categories", {})
                description = [row.get("descriptionPlain", "")]
                for section in row.get("lists") or []:
                    description.extend([section.get("text", ""), plain(section.get("content"))])
                description.append(row.get("additionalPlain", ""))
                jobs.append(dict(posting_id=row["id"], source_id=row["id"], requisition_id=None,
                                 title=row["text"], full_text=lever_text(row), description="\n".join(filter(None, description)),
                                 location=categories.get("location"), type=categories.get("commitment"), workplace=row.get("workplaceType"),
                                 url=row["hostedUrl"], posted=None))
            if len(rows) < 50:
                break
    else:
        raise ValueError("This company uses manual links.")
    result = {}
    for job in jobs:
        key = str(job["posting_id"] or "")
        if not key or key in result or not job["title"].strip():
            raise ValueError("Invalid or duplicate posting in source response.")
        web_link(job["url"])
        result[key] = dict(job, posting_id=key, title=job["title"].strip(), employer=company.name,
                           source=company.ats, full_text_verified=bool(job["full_text"].strip()))
    return result
