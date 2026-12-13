"""Extract applicant criteria while preserving mandatory and optional section boundaries."""

import os
import re
from jobyukti.matching.extractor import extract
from jobyukti.matching.experience import normalize

OPTIONAL = r"strongly preferred|great if you also have|good[- ]to[- ]have skills|good to haves|strong differentiators|preferred experience|preferred(?: qualifications| skills)?|nice[- ]to[- ]haves?|good to have|bonus(?: points)?|even better if you have"
MANDATORY = r"candidate profile|other requirements|who can apply|skills required|educational qualifications|experience (?:and|&) qualifications|what we require|what you.ll need|ideal candidate|who we want|what we are looking for|who we.re looking for|must-have skills|qualifications & experience|candidate persona|eligibility|what you.ll bring to the table|minimum qualifications|required qualifications|mandatory qualifications?|must[- ]haves?|what it takes|what you.ll bring|mandatory qualification|who you are|what you bring|what we(?:.re| are) looking for|more about you|qualifications|requirements"
DUTIES = r"internship benefits|application screening|perks(?: and benefits)?|company culture|why join(?: us)?|you.ll fit right in if you|recruitment fraud alert|about us|about company|other perks|about the internship|what we offer|what you get|why weekday|benefits of joining[^\n:]*|what you.ll learn|about us|about the company|company description|who we are|(?:key |your |job |primary |main |essential )?(?:duties(?: and responsibilities)?|responsibilities)|what you(?: will|[\u2019']ll) do"
OTHER = r"what you.ll gain|why join us|what we offer|benefits|equal opportunities|about the role|sounds exciting|you will thrive here if you|why (?:drivetrain|enterpret)"
# The heading is case insensitive, but a flattened heading ends before a capitalized sentence.
SECTION_HEAD = re.compile(r"(?<!\w)(?i:(posting details|compensation (?:and|&) benefits|" + OPTIONAL + "|" + MANDATORY + "|" + DUTIES + "|" + OTHER + r"))(?=\s*[:?]|[ \t]*$|\s+[A-Z0-9•\-])", re.M)
YEARS = re.compile(r"\b(\d+)(?:\s*[-–]\s*\d+)?\+?\s*(?:years?|yrs?)\b", re.I)
EXPLICIT = re.compile(r"\b(must|required|mandatory|minimum|at least|graduation year|class of|batch of|graduating|pursuing|start by|available by|no active backlogs|authorized to work|available for|cgpa|no experience|open to all applicants)\b", re.I)
OPTIONAL_INLINE = re.compile(r"\b(preference given|preferred|preferably|desirable|nice[- ]to[- ]have|a plus|strong plus|added advantage|given to candidates|bonus|not (?:necessary|required)|would be helpful)\b", re.I)


SCHEDULE = re.compile(r"^(?:duration|working days|work schedule|shifts|work timings|start date|internship duration|onsite role|rotational shift):|\d+\s*(?:days/week|[- ]months? (?:paid )?internship)|\d+\s*(?:am|pm)\s*[-–]", re.I)
JOINING = re.compile(r"\b(?:start(?:ing)? date|joining date|immediate (?:start|joining)|(?:join|start)(?:ing)? (?:immediately|by)|available (?:to (?:join|start) |from )|immediate joiners?)\b", re.I)
TERM = re.compile(r"\b\d+[- ]months?\s+(?:(?:paid|remote|hybrid|on[- ]?site)\s+)*(?:[\w-]+\s+){0,3}internship\b", re.I)
NOTE_CONDITION = re.compile(r"\b(?:office\s+\d+ days a week|[\w-]+ state only|hands-on (?:coding|programming) skills)\b", re.I)
NON_REQUIREMENT = re.compile(
    r"equal[- ]opportunit|without regard to|protected (?:status|characteristic)|celebrates diversity|"
    r"(?:can|may) also apply|are welcome to apply|we.re looking for someone who$|"
    r"have relevant skills and interests$|only those candidates can apply who$|"
    r"(?:an advantage|all count|academic benchmark will be considered)$|"
    r"^.*\b(?:do not|don.t) need a perfect resume|"
    r"^(?:our |we believe|we care about|we are committed to|this role offers|as the first point of contact|"
    r"interest in setting|enjoys? talking|highly organi[sz]ed|you close loops|"
    r"ability to (?:work independently|take feedback)|(?:is )?comfortable (?:operating in ambiguity|working independently)|"
    r"willingness to learn|openness to learning|takes initiative|you sweat the details|"
    r"when a batch is yours|you care about the quality|a box that.s slightly off|"
    r"you follow guidelines|you.re precise and patient|is (?:target.driven|consistent and disciplined)|"
    r"learns quickly|wants to understand how businesses|detail.oriented|a love for games|"
    r"ability to work in a fast.paced|an interest in software development and emerging technologies|"
    r"communication & influence:|ability to f?communicate with different departments)", re.I)


def mandatory_clauses(description):
    if description and os.environ.get("JOBYUKTI_EXTRACTOR", "llm") != "rules":
        try:
            items, rejected = extract(description)
            warning = f"Review the posting: {rejected} model items failed evidence validation." if rejected else ""
            return [item["text"] for item in items if item["mandatory"]], warning
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return list(rule_criteria(description)), f"Model extraction needs review. Using fallback: {exc}"
    return list(rule_criteria(description)), ""


def criteria(description):
    yield from mandatory_clauses(description)[0]


def rule_criteria(description):
    section = "general"
    description = re.sub(r"we['’]d love to meet someone who|what we['’]d love to see|what we need from you",
                         "Qualifications:", description or "", flags=re.I)
    has_qualifications = re.search(r"(?im)^[ \t]*(?:" + MANDATORY + r")[ \t]*:?[ \t]*$", description)
    description = re.sub(r"(?im)^skills[ \t]*$", "Benefits:" if has_qualifications else "Qualifications:", description)
    # Isolated fields resume applicant-facing text after pay, duties, or benefits.
    description = re.sub(r"(?im)^(?:experience|details|role overview|note)[:]?[ \t]*$", "Posting details:", description)
    description = re.sub(r"(?im)^(?:stipend|deadline|salary):[ \t]*\S[^\n]*$", "", description)
    description = re.sub(r"(?im)^(?:stipend|deadline|salary):[ \t]*$", "Benefits:", description)
    description = re.sub(r"(?im)^[ \t]*(?:[0-9]+|[A-Z])\.\s+(?=\S)", "", description)
    description = re.sub(r"(?im)^.*(?:candidates may gain practical exposure to|committed to an inclusive and diverse team|is an equal.opportunity employer).*$", "Benefits:", description)
    description = re.sub(r"(?im)^other requirements:\s*$", "Qualifications:", description)
    description = re.sub(r"(?m)^\s*(?:#{1,6} +|\*\*)([^\n*]+?)(?:\*\*)?[ \t]*$", r"\1", description)
    # A trailing preference qualifies the preceding sentence; it is not a new heading.
    description = re.sub(r"(?im)\b(is|are) preferred(?=[.!]?[ \t]*(?:$|\n))", r"\1 desirable", description)
    description = re.sub(r"(?im)(?<!strongly)(?<=\S) ([Pp]referred)(?=[.!]?[ \t]*$)", " desirable", description)
    pieces = []
    start = 0
    for heading in SECTION_HEAD.finditer(description):
        line_start = description.rfind("\n", 0, heading.start()) + 1
        prefix = description[line_start:heading.start()].strip()
        suffix = description[heading.end():].partition("\n")[0].strip()
        if re.fullmatch(r"must[- ]haves?", heading[0], re.I) and suffix and not suffix.startswith(":"):
            # In a sentence this is an obligation, not a change of section.
            continue
        if prefix and not suffix and not prefix.endswith((".", "!", "?", ":")) and not prefix.istitle():
            continue
        pieces.extend((description[start:heading.start()], heading[0]))
        start = heading.end()
    pieces.append(description[start:])
    for i, block in enumerate(pieces):
        if i % 2:
            section = ("general" if block.casefold() == "posting details" else
                       "optional" if re.fullmatch(OPTIONAL, block, re.I) else
                       "mandatory" if re.fullmatch(MANDATORY, block, re.I) else
                       "duties" if re.fullmatch(DUTIES, block, re.I) else "excluded")
            continue
        for raw in re.split(r"(?<=[.!?])\s+|[;\n•]+|,\s*(?:but |and )?(?=(?:must|required|mandatory)\b)", block, flags=re.I):
            clause = raw.strip().strip(" \t\r\n.!?•:-")
            if not clause or re.fullmatch(r"(?:[0-9]+|[A-Z]|other|required|about the work)", clause, re.I):
                continue
            # Explicit application restrictions occasionally follow an unrelated section.
            if re.match(r"(?:note: )?please apply only if ", clause, re.I):
                yield clause
                continue
            if section == "optional" or re.search(r"\b(?:not mandatory|(?:also )?welcome(?: to apply)?$|open to students, freshers|(?:interns?|you) will gain)\b", clause, re.I):
                continue
            if section in {"duties", "excluded"}:
                # Benefits can state the contract term as well as compensation.
                if section == "excluded" and not OPTIONAL_INLINE.search(clause):
                    if re.match(r"^(?:(?:internship )?duration|start date|joining date):", clause, re.I):
                        yield clause
                    elif term := TERM.search(clause):
                        yield term[0]
                continue
            if NON_REQUIREMENT.search(clause) and not re.search(r"work independently in a remote environment", clause, re.I):
                continue
            if OPTIONAL_INLINE.search(clause):
                # Retain a mandatory prefix before an optional embellishment.
                prefix = re.split(r",\s*(?:preferably|ideally|but .*preferred)|,\s*(?=\d+[^,;]*(?:preferred|desirable)\b)|\s+and\s+(?=.+ (?:preferred|desirable)$)", clause, maxsplit=1, flags=re.I)[0]
                if prefix == clause:
                    continue
                clause = prefix
            if re.match(r"(?:our |we believe|we care about|sounds exciting|apply at|we offer|benefits include)", clause, re.I):
                continue
            if section == "mandatory" or EXPLICIT.search(clause) or SCHEDULE.search(clause) or JOINING.search(clause) or NOTE_CONDITION.search(clause) or normalize(clause):
                yield clause
            elif term := TERM.search(clause):
                yield term[0]


def question_key(clause):
    return "Requirement: " + " ".join(clause.casefold().split())
