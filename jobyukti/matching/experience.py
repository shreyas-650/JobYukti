"""Normalize applicant experience independently of an employer's choice of words."""
from dataclasses import dataclass
import re

WORDS = dict(zip("zero one two three four five six seven eight nine ten eleven twelve".split(), range(13)))
NUMBER = r"(?:\d+(?:\.\d+)?|" + "|".join(WORDS) + ")"
SPAN = re.compile(rf"\b(?P<cap>up to |at most |maximum (?:of )?)?(?:between )?(?P<low>{NUMBER})"
                  rf"(?:\s*(?:[-–—]|to|and)\s*(?P<high>{NUMBER}))?\s*\+?\s*(?P<unit>years?|yrs?|months?)\b", re.I)
PRIOR = re.compile(r"\b(?:prior|previous|completed) (?:engineering |relevant )?internship\b", re.I)


@dataclass(frozen=True)
class Experience:
    min_years: float | None
    max_years: float | None
    type: str
    alternative: bool = False


def quantity(text):
    return WORDS[text] if text in WORDS else float(text)


def normalize(text):
    text = text.casefold().strip(" .")
    if re.search(r"\b(?:preferred|optional|nice[- ]to[- ]have|not mandatory)\b", text):
        return []
    alternative = bool(re.search(r"\bor (?:equivalent|comparable)\b", text))
    if re.search(r"\bno (?:prior |work |professional )?experience (?:is )?(?:required|needed)", text):
        return [Experience(0, None, "any")]
    if re.match(r"duration\s*:", text) or re.search(r"service lock-in period", text):
        return []
    spans = list(SPAN.finditer(text))
    result = []
    for i, m in enumerate(spans):
        tail = text[m.end():spans[i+1].start() if i+1 < len(spans) else None].strip(" ,:-.")
        if re.match(r"ago|old\b|roadmap|architecture decisions|and work backwards|of study|commitment", tail):
            continue
        if m["unit"].startswith("month") and not (
            re.match(r"(?:(?:of|work|professional|relevant|prior|internship|industry)\s+)*experience\b", tail)
            or re.search(r"\b(?:worked(?: for)?|experience(?: of)?)\s*$", text[:m.start()])
        ):
            continue
        scale = 12 if m["unit"].startswith("month") else 1
        low = quantity(m["low"]) / scale
        high = quantity(m["high"]) / scale if m["high"] else None
        if m["cap"]:
            high, low = low, 0
        generic = re.fullmatch(r"(?:(?:of|professional|work|relevant|industry|total|experience|exp|minimum|"
                               r"required|mandatory|or|equivalent|more|less)\b[\s.,:-]*)*", tail)
        kind = "any" if generic else "domain-specific"
        if "internship experience" in text:
            kind = "internship"
        result.append(Experience(low, high, kind, alternative))
    if not result and PRIOR.search(text):
        result.append(Experience(0, None, "internship", alternative))
    elif not result and re.search(r"\b(?:prior |professional |hands-on )?experience (?:with|in|building|working)\b", text):
        result.append(Experience(None, None, "domain-specific", alternative))
    return result


def assess(requirements, facts, clause):
    raw = facts.get("Years of work experience", facts.get("Experience", "")).strip().lower()
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:years?|yrs?)?", raw)
    total = float(match[1]) if match else None
    outcomes = []
    for req in requirements:
        result = None
        if total is not None and req.min_years is not None and total < req.min_years:
            result = False
        elif req.type == "internship":
            answer = facts.get("Previous engineering internship", "").casefold()
            if "engineering" in clause.lower() and answer == "no":
                result = False
            elif answer == "yes" and req.min_years == 0 and re.fullmatch(
                    r"(?:at least one |must have a |a )?(?:prior|previous) internship(?: in a relevant engineering or backend/ai role)?", clause, re.I):
                result = True
        elif req.min_years is None:
            result = None
        elif total is not None and (req.max_years is None or total <= req.max_years):
            other_conditions = re.search(r"\b(?:and must|and proficiency|excellent|strong|certified|certification)\b", clause, re.I)
            if not other_conditions and (req.type == "any" or (total == 0 and req.min_years == 0)):
                result = True
        elif total is None and req.min_years == 0 and req.max_years is None and req.type == "any":
            result = True
        outcomes.append(None if result is False and req.alternative else result)
    return False if False in outcomes else None if None in outcomes else True
