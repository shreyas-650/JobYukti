"""Conservative eligibility checks for confirmed, unexpired candidate facts."""

import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import parse_qs, urlsplit

from jobyukti.discovery.text import description as posting_description
from jobyukti.matching.questions import parts
from jobyukti.matching.criteria import JOINING, criteria, mandatory_clauses, question_key
from jobyukti.matching.experience import assess, normalize
from jobyukti.discovery.companies import COMPANIES
from jobyukti.profile.model import confirmed_facts


def terms(value):
    return [s.strip().casefold() for s in re.split(r"[,;\n]", value or "") if s.strip()]


def contains(text, term):
    return re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I) is not None


@dataclass
class Match:
    status: str
    reasons: list
    warnings: list
    score: int
    skills: list
    roles: list


def link_warnings(job):
    url = urlsplit(job["url"])
    host = url.hostname or ""
    company = next((c for c in COMPANIES if c.name.casefold() == job["employer"].casefold()), None)
    official = company and (host == company.website or host.endswith("." + company.website))
    if company and company.board:
        careers = urlsplit(company.careers)
        official = official or (host == careers.hostname and url.path.startswith("/" + company.board + "/"))
    warnings = []
    if not official or url.scheme != "https" or url.username:
        warnings.append(f"Check the link: {host} is not a verified careers domain for this employer.")
    if any(k.lower() in {"url", "redirect", "redirect_url", "target", "destination", "redirect_uri"}
           for k in parse_qs(url.query)) or host in {"bit.ly", "tinyurl.com", "t.co"}:
        warnings.append(f"This link may redirect: {job['url']}")
    for clause in re.split(r"[.!?;\n]", posting_description(job)):
        if re.search(r"\b(application fee|registration fee|training fee|fee.based internship|"
                     r"pay (?:a |an )?(?:deposit|fee)|paid training program|training program(?:me)?)\b",
                     clause, re.I) and not re.search(r"\b(?:no|without|never (?:charge|ask for)|do not (?:charge|ask for))\s+(?:an? |any )?(?:application |registration |training )?(?:fee|payment)s?\b", clause, re.I):
            warnings.append("Check the terms: " + clause.strip()[:250])
    return warnings


def number_requirement(field, quantity, unit, facts, upper=None):
    raw = facts.get(field, "").lower()
    found = re.fullmatch(r"(\d+(?:\.\d+)?)\s*" + unit, raw)
    if not found:
        return None
    actual = float(found[1])
    if upper is not None and actual > float(upper):
        return None  # Some employers use ranges as guidance; review the upper limit.
    return actual >= float(quantity)


def check_clause(clause, facts, today):
    """Return True, False or None for one complete, supported requirement."""
    text = clause.casefold().strip(" •:-")
    text = re.sub(r"^(?:(?:minimum requirements?|requirements?|required|must have)\s*:\s*)", "", text)
    text = re.sub(r"\s+(?:is |are )?(?:mandatory|required)$", "", text)
    text = re.sub(r"^(?:candidates? (?:must|need to) have|must have)\s+", "", text)
    if text in {"no experience required", "no experience", "open to all applicants", "no minimum experience"}:
        return True
    if re.fullmatch(r"no (?:prior )?(?:professional |work )?experience(?: is)?", text):
        return True
    start = re.fullmatch(r"(?:available (?:to start )?by|(?:start|join) by) (\d{4}-\d\d-\d\d)", text)
    if start:
        try:
            return date.fromisoformat(facts.get("Availability", "")) <= date.fromisoformat(start[1])
        except ValueError:
            return None
    if JOINING.search(text):
        return None
    schools = re.findall(r"\b(?:iiit|iit|nit)s?\b", text)
    if schools and "only" in text:
        school = facts.get("Institution", "").lower()
        if not school:
            return None
        families = {"iit": "indian institute of technology", "nit": "national institute of technology",
                    "iiit": "indian institute of information technology"}
        return any(re.search(r"\b" + s.rstrip("s") + r"\b", school) or families[s.rstrip("s")] in school
                   or (s.startswith("iiit") and "international institute of information technology" in school) for s in schools)
    if re.search(r"\b(?:degree|b[ .]?tech)\b.*(?:equivalent|related)", text):
        return None
    if text.startswith("duration:"):
        duration = re.fullmatch(r"duration:\s*(\d+)\s*(months?|years?)", text)
        if duration:
            return number_requirement("Available internship duration", int(duration[1]) * (12 if duration[2].startswith("year") else 1), r"months?", facts)
    experience = normalize(clause)
    if experience:
        return assess(experience, facts, clause)
    grad = re.fullmatch(r"(?:graduat(?:ion year|ing|es?)(?: in| of)?|class of|batch of)\s*:?\s*(20\d\d)(?:\s*[-–]\s*(20\d\d))?(?: only)?", text)
    if grad:
        year = re.fullmatch(r"(20\d\d)(?: \(expected\))?", facts.get("Graduation year", ""))
        return int(grad[1]) <= int(year[1]) <= int(grad[2] or grad[1]) if year else None
    degree = re.fullmatch(r"(?:pursuing (?:a )?)?(b\.?tech|m\.?tech|ph\.?d)(?: in ([\w &-]+))?", text)
    if degree:
        actual = facts.get("Degree", "").casefold().replace(".", "")
        if not actual:
            return None
        if actual != degree[1].replace(".", ""):
            return None  # A different recorded degree does not establish the absence of another.
        if degree[2] and degree[2] != facts.get("Branch", "").casefold():
            return None
        if text.startswith("pursuing"):
            year = re.fullmatch(r"(20\d\d) \(expected\)", facts.get("Graduation year", "").lower())
            return True if year and int(year[1]) >= today.year else None
        if not text.startswith("pursuing") and "expected" in facts.get("Graduation year", "").lower():
            return None
        return True
    marks = re.fullmatch(r"(?:minimum |at least )?(?:cgpa(?: of)?\s*:?\s*)(\d+(?:\.\d+)?)(?:/10)?", text)
    percent = re.fullmatch(r"(?:minimum |at least )?(\d+(?:\.\d+)?)% (?:marks|aggregate)", text)
    if percent:
        achieved = re.fullmatch(r"(\d+(?:\.\d+)?)%(?: marks| aggregate)?", facts.get("Academic results", "").lower())
        return float(achieved[1]) >= float(percent[1]) if achieved else None
    if marks:
        result = re.fullmatch(r"(?:cgpa\s*:?\s*)?(\d+(?:\.\d+)?)/10(?:\s*[,;].*)?", facts.get("Academic results", "").lower())
        return float(result[1]) >= float(marks[1]) if result else None
    if text in {"no active backlogs", "no standing backlogs"}:
        value = facts.get("Academic results", "").lower()
        if re.search(r"\b(?:no|0) active backlogs\b", value):
            return True
        return False if re.search(r"\b[1-9]\d* active backlogs?\b", value) else None
    duration = re.fullmatch(r"(?:available for |internship (?:duration of |duration:? )?)(?:at least )?(\d+) months?", text)
    if duration:
        return number_requirement("Available internship duration", duration[1], r"months?", facts)
    country = re.fullmatch(r"(?:must be |legally )?(?:authorized|authorised|eligible) to work in ([a-z ]+)", text)
    if country:
        countries = terms(facts.get("Work authorization"))
        return True if country[1] in countries else None
    return None


def job_requirements(job, clauses=None):
    yield from criteria(posting_description(job)) if clauses is None else clauses
    text = posting_description(job)
    if re.fullmatch(r"full[ -]?time", job.get("type") or "", re.I):
        yield "Available to work full-time"
    mode = job.get("workplace") or ""
    if mode in {"onsite", "hybrid"}:
        days = re.search(r"\b(one|two|three|four|five|[1-7]) days?\s*(?:a |per |/)week", text, re.I)
        schedule = f" ({days[0]})" if days else ""
        yield f"Available for {mode} work in {job.get('location') or 'the posted location'}{schedule}"


def evaluate(job, profile, skill_weight=1, role_weight=3, today=None, *, extraction=None):
    facts = confirmed_facts(profile, today)
    description = posting_description(job)
    warnings = link_warnings(job)
    reasons, failures, unclear = [], [], []
    if job["status"] == "Closed":
        failures.append("The employer removed this opening.")
    elif job["status"] == "Needs recheck":
        unclear.append("The opening needs an availability check.")
    if job["employer"].casefold() in terms(profile["preferences"].get("Excluded employers")):
        failures.append("This company is on your skip list.")
    clauses, extraction_error = mandatory_clauses(description) if extraction is None else extraction
    if extraction_error:
        unclear.append(extraction_error)
    for clause in dict.fromkeys(job_requirements(job, clauses)):
        if soft_skill_only(clause):
            reasons.append("Non-blocking: " + clause)
            continue
        result = check_clause(clause, facts, today or date.today())
        low = clause.casefold()
        window = re.search(r"passing out date between (20\d\d)\s*[-–]\s*(20\d\d)", low)
        if window:
            graduation = re.search(r"\b20\d\d\b", facts.get("Graduation year", ""))
            if graduation and not int(window[1]) <= int(graduation[0]) <= int(window[2]):
                result = False
        if result is None:
            answer = facts.get(question_key(clause), "").casefold()
            if answer in {"yes", "no"}:
                result = answer == "yes"
        if result is None:
            for part in parts(clause):
                answer = facts.get(question_key(part), "").casefold()
                if answer == "yes":
                    reasons.append("Meets: " + part)
                elif answer == "no":
                    failures.append("Does not meet: " + part)
                else:
                    unclear.append("Confirm requirement: " + part)
        elif result:
            reasons.append("Meets: " + clause)
        else:
            failures.append("Does not meet: " + clause)
    if not failures and not unclear and not any(r.startswith("Meets: ") for r in reasons):
        unclear.append("The posting does not clearly state its mandatory requirements.")
    extracted = any(not soft_skill_only(c) for c in clauses)
    verified = bool(job.get("full_text_verified") and (job.get("full_text") or "").strip())
    if not extracted and not unclear:
        unclear.append("No mandatory requirement was extracted from the posting text.")
    if not verified:
        unclear.append("Full posting text has not been verified.")
    matches = [s for s in terms(facts.get("Skills")) if contains(job["title"] + " " + description, s)]
    roles = [r for r in terms(profile["preferences"].get("Preferred roles")) if contains(job["title"], r)]
    status = "Ineligible" if failures else "Needs review" if unclear else "Eligible"
    if extraction_error or not verified or not extracted:
        status = "Needs review"
    return Match(status, failures + unclear + reasons, warnings, len(matches)*skill_weight + len(roles)*role_weight, matches, roles)


def soft_skill_only(clause):
    """Ignore interpersonal traits while preserving concrete qualifications in mixed clauses."""
    soft = re.search(r"\b(communicat\w*|teamwork|team player|collaborat\w*|problem[- ]solving|ownership|"
                     r"self[- ](?:starter|driven)|proactive|curiosity|curious|adaptab\w*|interpersonal|"
                     r"attention to detail|growth mindset|tenure of effort matters)\b", clause, re.I)
    if re.fullmatch(r"able to explain .+ clearly in writing", clause, re.I):
        return True
    if not soft:
        return False
    clause = re.sub(r"\b(?:written|verbal|oral|spoken) english communication\b", "communication", clause, flags=re.I)
    hard = re.search(r"\d|\b(python|sql|java\w*|c\+\+|rust|golang|aws|degree|certifi\w*|internship|"
                     r"years?|months?|engineering|software|backend|system design|algorithm\w*|project|"
                     r"language fluency|fluent|english|hindi|on[- ]?site|work authorization|protocol\w*|"
                     r"debugging|database\w*|programming|production|distributed|technical skills)\b", clause, re.I)
    return not hard
