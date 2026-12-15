"""Finder controls and explanations for the selected job."""

from jobyukti.discovery.text import description

import re
from datetime import date

import streamlit as st

from jobyukti.matching.review import early_career, allowed_by_posting, review
from jobyukti.profile.model import confirmed_facts
from jobyukti.matching.criteria import criteria
from jobyukti.matching.experience import normalize
from jobyukti.matching.engine import evaluate, terms
from jobyukti.profile.store import read_profile


def work_mode(job):
    text = " ".join(filter(None, (job.get("workplace"), job["location"], job["title"]))).lower()
    if "hybrid" in text:
        return "Hybrid"
    if "remote" in text:
        return "Remote"
    if re.search(r"on[ -]?site|in[ -]office", text):
        return "On-site"
    return "Unknown"


def job_type(job):
    value = job.get("type")
    if value:
        return str(value).strip().lower().replace("-", " ")
    if re.search(r"\bintern(?:ship)?\b", job["title"], re.I):
        return "internship"
    return "unknown"


def recent(job, days):
    try:
        age = (date.today() - date.fromisoformat((job["posted"] or "")[:10])).days
        return 0 <= age <= days
    except ValueError:
        return False


def relevant(job):
    title = job["title"]
    if re.search(r"\b(finance|hr|legal|content|sales|recruit\w*|people (?:ops|operations))\b", title, re.I):
        return False
    return bool(re.search(r"\b(software|sde\d*|sdet|back[- ]?end|front[- ]?end|full[- ]?stack|ml|ai|machine learning|"
                          r"deep learning|data scien\w*|data analyst|research engineer\w*)\b", title, re.I)
                or ("research intern" in title.lower() and re.search(r"\b(llms?|machine learning)\b", description(job), re.I)))


def fresher_fit(job, year=2027):
    clauses = list(criteria(description(job)))
    requirements = [r for clause in clauses for r in normalize(clause)]
    if any((r.min_years or 0) > 0 or r.type == "internship" for r in requirements if not r.alternative):
        return False
    windows = re.findall(r"(?:class of|batch of|graduat(?:ing|ion year)(?: in)?|passing out date between)\s*:?\s*"
                         r"(20\d\d)(?:\s*(?:[-–]|to|and)\s*(20\d\d))?", " ".join(clauses), re.I)
    cohort = any(int(a) <= year <= int(b or a) for a, b in windows)
    if windows and not cohort:
        return False
    return bool(cohort or any(r.min_years == 0 for r in requirements)
                or re.search(r"\bintern(?:ship)?\b|student program|new grad|fresher", job["title"], re.I)
                or str(job.get("type", "")).lower() in {"intern", "internship"})


def in_india(job):
    return bool(re.search(r"\b(?:india|bengaluru|bangalore|hyderabad|chennai|pune|mumbai|delhi|gurugram|gurgaon|noida|kolkata|ahmedabad|kochi)\b",
                          job.get("location") or "", re.I))


def role_key(job):
    return tuple(" ".join(job[k].casefold().split()) for k in ("employer", "title"))


def ranked_jobs(data_dir, jobs):
    profile, _ = read_profile(data_dir)
    india = st.checkbox("Jobs in India", value=True, help="Includes remote jobs open to people in India.")
    fresh = st.checkbox("Internships & fresher jobs", value=True)
    year = st.checkbox("Jobs for 2027 graduates", value=True)
    school = st.checkbox("Hide jobs that exclude my college", value=True)
    institution = confirmed_facts(profile).get("Institution", "")
    results = []
    for job in jobs:
        if india and not in_india(job) or fresh and not early_career(job):
            continue
        if not allowed_by_posting(job, institution, year, school):
            continue
        match, items = review(job, profile, data_dir)
        results.append(dict(job, _match=match, _items=items))
    return sorted(results, key=lambda j: (-j["_match"].score, j["title"], j["employer"], j["_key"]))
