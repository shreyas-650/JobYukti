"""Versioned, portable candidate profile. Blank facts are represented by absence."""

import base64
import binascii
import json
import re
from jobyukti.privacy import check_profile, private_kind
from datetime import date

CONTACT_FIELDS = ("First name", "Last name", "Full name", "Email", "Country", "Phone",
                  "LinkedIn URL", "GitHub URL", "Portfolio URL", "LeetCode URL", "GeeksforGeeks URL")
WORK_FIELDS = ("Preferred work locations", "Willing to relocate", "Preferred work types",
               "Availability", "Available internship duration", "Available to work full-time")
EMPLOYMENT_FIELDS = ("Current employer", "Current job title", "Employment status", "Notice period")
PAY_FIELDS = ("Current pay", "Expected pay")
PAY_ROLES = ("Internship", "Full-time", "Part-time", "Contract")
PAY_PERIODS = ("Monthly", "Yearly")
PAY_TYPES = ("Salary", "CTC", "Stipend")
FACTS = ("Degree", "Branch", "Institution", "Graduation year", "Skills", "Experience", *WORK_FIELDS,
         "Academic results", "Work authorization", "Years of work experience",
         "Previous engineering internship", *CONTACT_FIELDS, *EMPLOYMENT_FIELDS, *PAY_FIELDS)
PREFERENCES = ("Preferred roles", "Locations", "Internship duration", "Stipend / salary",
               "Excluded employers")
MAX_RESUME = 5 * 1024 * 1024
MAX_JSON = 8 * 1024 * 1024


def empty_profile():
    return {"version": 1, "facts": {}, "preferences": {}, "answers": {}, "resume": None}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _day(value):
    if value is None:
        return None
    _require(isinstance(value, str), "Dates must use YYYY-MM-DD.")
    parsed = date.fromisoformat(value)
    _require(parsed.isoformat() == value, "Dates must use YYYY-MM-DD.")
    return parsed


def validate(profile):
    _require(isinstance(profile, dict) and profile.keys() == empty_profile().keys()
             and type(profile["version"]) is int and profile["version"] == 1,
             "Unsupported profile format.")
    for section in ("facts", "preferences", "answers"):
        _require(isinstance(profile[section], dict), f"Invalid {section}.")
    for field, fact in profile["facts"].items():
        selection = field.startswith("Choice: ")
        allowed = {"value", "source", "confirmed_on", "expires_on"}
        if selection:
            allowed.update(("options", "selected", "multiple"))
        if field in PAY_FIELDS:
            allowed.update(("role", "currency", "period", "basis"))
        _require((field in FACTS or field.startswith(("Requirement: ", "Form: ")) or selection) and isinstance(fact, dict)
                 and fact.keys() <= allowed and allowed - {"confirmed_on", "expires_on"} <= fact.keys()
                 and _text(fact["value"]) and _text(fact["source"]), "Invalid fact or source.")
        if field in PAY_FIELDS:
            _require(fact["role"] in PAY_ROLES and fact["period"] in PAY_PERIODS
                     and fact["basis"] in PAY_TYPES and _text(fact["currency"])
                     and re.fullmatch(r"[A-Z]{3}", fact["currency"])
                     and re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", fact["value"]),
                     "Check the amount, role type, currency and pay period.")
        if selection:
            options, selected = fact["options"], fact["selected"]
            _require(isinstance(options, list) and isinstance(selected, list) and selected
                     and all(_text(o) for o in options + selected)
                     and len(set(options)) == len(options) and len(set(selected)) == len(selected)
                     and set(selected) <= set(options) and type(fact["multiple"]) is bool
                     and (fact["multiple"] or len(selected) == 1)
                     and fact["value"] == " · ".join(selected), "Invalid saved selection.")
        confirmed, expires = _day(fact.get("confirmed_on")), _day(fact.get("expires_on"))
        _require(not confirmed or confirmed <= date.today(), "Confirmation date is in the future.")
        _require(not confirmed or not expires or expires >= confirmed,
                 "Expiry precedes confirmation.")
    for field, value in profile["preferences"].items():
        _require(field in PREFERENCES and _text(value), "Invalid preference.")
    for question, answer in profile["answers"].items():
        _require(_text(question) and _text(answer), "Each screening question needs an answer.")
    resume = profile["resume"]
    if resume is not None:
        _require(isinstance(resume, dict) and resume.keys() == {"format", "content"}
                 and resume["format"] in ("pdf", "docx") and isinstance(resume["content"], str),
                 "Invalid resume attachment.")
        try:
            raw = base64.b64decode(resume["content"], validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("Invalid resume encoding.") from exc
        _require(0 < len(raw) <= MAX_RESUME, "Resume must be at most 5 MiB.")
    return profile


def encode(profile):
    validate(profile)
    check_profile(profile)
    raw = json.dumps(profile, ensure_ascii=False, sort_keys=True, indent=2).encode()
    _require(len(raw) <= MAX_JSON, "Profile exceeds 8 MiB.")
    return raw


def decode(raw):
    _require(len(raw) <= MAX_JSON, "Profile exceeds 8 MiB.")
    try:
        profile = validate(json.loads(raw))
        for fact in profile["facts"].values():
            fact.setdefault("confirmed_on", None)
            fact.setdefault("expires_on", None)
        return profile
    except (RecursionError, UnicodeError) as exc:
        raise ValueError("Invalid profile JSON.") from exc


def confirmed_facts(profile, today=None):
    today = today or date.today()
    return {field: fact["value"] for field, fact in profile["facts"].items()
            if not private_kind(field, *fact.get("options", []))
            and fact.get("confirmed_on") and _day(fact["confirmed_on"]) <= today
            and (not fact.get("expires_on") or _day(fact["expires_on"]) >= today)}
