"""Evidence and deterministic browsing filters for a manual application."""
import re
from datetime import date

from jobyukti.discovery.text import description
from jobyukti.matching.criteria import question_key, rule_criteria
from jobyukti.matching.engine import check_clause, evaluate
from jobyukti.matching.extractor import extract
from jobyukti.matching.questions import answer_suggestion

HINTS = {"Eligible": "Likely fit", "Needs review": "Check requirements", "Ineligible": "Likely blocked"}


def review(job, profile, data_dir):
    body = description(job)
    try:
        items, rejected = extract(body, data_dir / "extraction-cache", cache_only=True)
    except (OSError, ValueError, TypeError, KeyError):
        items = []
        for clause in dict.fromkeys(rule_criteria(body)):
            quote = next((line.strip() for line in body.splitlines() if clause.casefold() in line.casefold()), "")
            items.append(dict(text=clause, evidence_quote=quote, mandatory=True))
        rejected = 0
    clauses = [i["text"] for i in items if i["mandatory"]]
    warning = "Some extracted details could not be verified." if rejected else ""
    return evaluate(job, profile, extraction=(clauses, warning)), items


def early_career(job):
    level = " ".join(str(job.get(k) or "") for k in ("title", "type", "level"))
    pattern = (r"\b(?:intern(?:ship)?|fresher|new[- ]grad(?:uate)?|entry[- ]level|"
               r"graduate (?:engineer(?:ing)? )?trainee|0\s*(?:[-–]|to)\s*1\s*(?:yr|year)s?|0 years?)\b")
    return bool(re.search(pattern, level, re.I) or re.fullmatch(r"0\s*[-–]\s*1", str(job.get("level", ""))))


def allowed_by_posting(job, institution, check_year, check_school):
    body = description(job)
    if check_year:
        years = job.get("graduation_years") or []
        if isinstance(years, (str, int)):
            years = [years]
        if years and all(re.fullmatch(r"20\d\d", str(y)) for y in years) and "2027" not in {str(y) for y in years}:
            return False
        for line in body.splitlines():
            cohort = re.fullmatch(r"\s*(?:class of|batch of|graduation year[s]?)\s*:?\s*(20\d\d)(?:\s*[-–]\s*(20\d\d))?(?: only)?[. ]*", line, re.I)
            if cohort and not int(cohort[1]) <= 2027 <= int(cohort[2] or cohort[1]):
                return False
    if check_school and institution:
        allow = {x.strip().casefold() for x in job.get("allowed_institutions", [])}
        deny = {x.strip().casefold() for x in job.get("excluded_institutions", [])}
        name = institution.strip().casefold()
        if name in deny or (allow and name not in allow):
            return False
        for line in body.splitlines():
            if re.fullmatch(r"\s*(?:from )?(?:IIT|NIT|IIIT)(?:\s*[/,]\s*(?:IIT|NIT|IIIT))* only[. ]*", line, re.I):
                if check_clause(line, {"Institution": institution}, date.today()) is False:
                    return False
            field, sep, values = line.partition(":")
            if sep and field.strip().lower() in {"allowed institutions", "excluded institutions"}:
                members = {v.strip().casefold() for v in re.split("[;,]", values) if v.strip()}
                if members and (name in members) == (field.strip().lower() == "excluded institutions"):
                    return False
    return True


def confirmed_answer(clause, facts):
    if answer := facts.get(question_key(clause)):
        return answer
    # Show the actual saved fact used by a supported numeric or academic check.
    for field in ("Institution", "Graduation year", "Academic results", "Years of work experience",
                  "Available internship duration", "Availability", "Degree", "Work authorization", "Previous engineering internship"):
        if field in facts and check_clause(clause, {}, date.today()) is None:
            if check_clause(clause, {field: facts[field]}, date.today()) is not None:
                return f"{field}: {facts[field]}"
    _, _, sources = answer_suggestion(clause, facts)
    if sources:
        return "Related confirmed details (review the full requirement): " + " · ".join(sources)
    return "No confirmed answer"
