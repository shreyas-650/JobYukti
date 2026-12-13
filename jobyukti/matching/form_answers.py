"""Reuse only confirmed answers whose meaning and scope match the form."""
import re
from datetime import date
from decimal import Decimal
from urllib.parse import urlsplit

from jobyukti.profile.model import CONTACT_FIELDS, confirmed_facts


_CONTACT_ALIASES = {
    "Full name": ("name", "first and last name"),
    "First name": ("given name", "firstname"),
    "Last name": ("surname", "family name", "lastname"),
    "Email": ("email address", "e-mail", "e-mail address", "personal email", "personal email address"),
    "Phone": ("phone number", "mobile", "mobile number", "mobile phone", "mobile phone number", "contact number"),
    "Portfolio URL": ("portfolio", "portfolio link", "portfolio website", "website", "website url",
                      "website link", "personal website", "personal website url", "personal website link",
                      "personal site", "personal portfolio", "personal portfolio url", "portfolio website url",
                      "website / portfolio", "portfolio / website", "website or portfolio", "portfolio or website"),
}
_CONTACT_NAMES = {field.casefold(): field for field in CONTACT_FIELDS}
for field, labels in _CONTACT_ALIASES.items():
    _CONTACT_NAMES.update(dict.fromkeys(labels, field))
for field in ("GitHub URL", "LinkedIn URL", "LeetCode URL", "GeeksforGeeks URL"):
    _CONTACT_NAMES.update(dict.fromkeys(
        (field.split()[0].casefold() + suffix for suffix in ("", " link", " profile", " profile url", " profile link")), field))


def wording(text):
    value = " ".join(text.casefold().strip(" .?*:✱").replace("’", "'").split())
    return value.replace("on-site", "onsite").replace("bangalore", "bengaluru")


CHOICES = {"checkbox", "checkbox_group", "radio", "select", "combobox", "multiselect"}
MULTIPLE = {"checkbox_group", "multiselect"}
_SENSITIVE = re.compile(
    r"\b(?:demographic\w*|self identif\w*|voluntary identification|eeoc?|equal (?:employment )?opportunit\w*|"
    r"diversity|inclusion survey|protected (?:class|status)|affirmative action|decline to (?:answer|state|disclose)|"
    r"prefer (?:not to|to not) (?:say|answer|disclose|identify)|"
    r"ethnic\w*|race(?! condition)|racial\w*|hispanic|latin[oaex]|indigenous|ancestry|national origin|"
    r"identify (?:yourself )?as|how (?:do|would) you identify|minority|ofccp|multiracial|"
    r"african american|asian|pacific islander|native american|alaska native|middle eastern|caste|"
    r"gender\w*|male|female|man|woman|women|men|non ?binary|transgender|cisgender|sex|sexual\w*|orientation|"
    r"pronouns?|lgbt\w*|queer|gay|lesbian|bisexual|heterosexual|he/him|she/her|they/them|"
    r"disabilit\w*|disabled|differently abled|impairment|medical condition|reasonable accommodation\w*|"
    r"special needs|veteran\w*|military|armed forces|served in|protected service|"
    r"age|aged|dob|birth ?date|birth ?day|(?:date|year) of birth|born|how old|years? (?:old|of age)|"
    r"religio\w*|faith|beliefs?|hindu\w*|christian\w*|muslim|islam|sikh\w*|buddhis\w*|jewish|atheist|"
    r"marital|pregnan\w*|nationality|citizen\w*|permanent resident\w*|residency status|"
    r"visa\w*|immigration|sponsor\w*|work permit|employment permit|authori[sz]\w*|right to work|"
    r"eligib\w* (?:to|for) (?:work|employment|be employed)|allowed to work|work eligibility|work status|"
    r"work (?:without restrictions|rights)|unrestricted right|entitled to work|permitted to work|permit to work|"
    r"employment eligibility|green card|h ?1b|e verify|i 9|stem opt|f 1|cpt|ead|"
    r"consent\w*|permission|privacy|data (?:processing|collection|retention|protection)|gdpr|"
    r"agree(?:ment)?|accept(?:ance)?|certif(?:y|ies)|acknowledg\w*|attest\w*|declar\w*|"
    r"terms|disclos\w*|legal\w*|lawful\w*|background check|binding|signature|truthful|"
    r"confirm|i verify|pledge|promise|undertake|compliance|opt in|subscribe|conflict of interest|non compete|"
    r"accurate (?:and|to)|true and (?:correct|complete)|under penalty|i understand|i hereby|"
    r"i (?:have )?(?:read|reviewed|affirm)|give my permission|by (?:applying|submitting|checking)|"
    r"criminal|convict\w*|export control|sanctions|social security|ssn|passport|government id)\b",
    re.I)
_PERSONAL_OPTION = re.compile(
    r"^(?:white|black|other race|straight|two or more races|multiracial|prefer not to say|"
    r"opt|permanent resident|(?:under |over |at least )?(?:16|18|21|25|35|45|55|65)(?:\+| to \d+| *[-–] *\d+)?)$", re.I)
_COMPANY = re.compile(
    r"\b(?:our company|this (?:company|role|position|job)|worked (?:at|for)|applied (?:at|to)|"
    r"know anyone|why (?:join|do you want)|relatives?|referr\w*|previously (?:worked|applied)|"
    r"recruit\w*|hear about|current employer|company name|company website|employer website)\b", re.I)


def sensitive_question(label, options=(), section=""):
    """Classify each source independently so a heading cannot become part of an answer key."""
    for item in (section, label, *options):
        text = re.sub(r"[\s_‐‑–—-]+", " ", re.sub(r"([a-z])([A-Z])", r"\1 \2", item)).strip(" .:*?").casefold()
        age_text = re.sub(r"\d+\s*\+?\s*(?:months?|mos?|weeks?|years? of experience)\b", "", text)
        if _SENSITIVE.search(text) or re.search(
                r"\b(?:are you|must be|i am|at least|over|under)\s+(?:at least |over |under )?(?:16|18|21)\b"
                r"|\b(?:16|18|21)\s*(?:\+|or older|or above|or over)", age_text):
            return True
    return any(_PERSONAL_OPTION.fullmatch(o.strip()) for o in options)


def manual_only(label, options=(), employer="", section=""):
    text = " ".join([label, *options])
    return bool(sensitive_question(label, options, section) or _COMPANY.search(text)
                or re.search(r"\bus\b", text) or (employer and re.search(
                    r"(?<!\w)" + re.escape(employer) + r"(?!\w)", text, re.I)))


def clean_saved_label(label):
    # Only remove a known appended location-widget message, never a qualifier.
    return re.sub(r"^(current location)\s*[*✱]?\s*no location found\.\s*try entering a different location.*$",
                  r"\1", label.strip(), flags=re.I | re.S)


def exclusive_option(option):
    return wording(option) in {"none", "none of the above", "none of these", "none apply", "none of these apply"}


def selection_valid(options, selected, multiple, minimum=1, maximum=None):
    return (len(set(options)) == len(options) and len(set(selected)) == len(selected)
            and minimum <= len(selected) <= (maximum if maximum is not None else len(options))
            and set(selected) <= set(options)
            and (len(selected) <= 1 or (multiple and not any(map(exclusive_option, selected)))))


def choice_fact(options, selected, multiple):
    if not selection_valid(options, selected, multiple):
        raise ValueError("Check the selected options before saving.")
    return dict(value=" · ".join(selected), source="Application choices", confirmed_on=date.today().isoformat(),
                expires_on=None, options=list(options), selected=list(selected), multiple=multiple)


def experience_answer(key):
    return key in {"Years of work experience", "Experience", "Previous engineering internship"} or (
        key.startswith(("Form: ", "Choice: ", "Requirement: ")) and
        bool(re.search(r"\b(?:experience|worked|working for|prior internship|previous internship)\b", key, re.I)))


def needs_reconfirmation(key, fact, today=None):
    if not experience_answer(key):
        return False
    day = today or date.today()
    stamp = fact.get("confirmed_on")
    return (not stamp or (day - date.fromisoformat(stamp)).days >= 90
            or bool(fact.get("expires_on") and date.fromisoformat(fact["expires_on"]) < day))


def form_facts(profile, today=None):
    return {k: v for k, v in confirmed_facts(profile, today).items()
            if not needs_reconfirmation(k, profile["facts"][k], today)
            and not sensitive_question(k, profile["facts"][k].get("options", ()))}


def experience_scope(label):
    """Only merge quantities for the same scope. Preserve qualifiers on unfamiliar skills."""
    text = wording(label).replace("full-time", "full time").replace("hands-on", "hands on")
    text = re.sub(r"\bmachine learning\b", "ml", text)
    if "experience" not in text:
        return None
    text = re.sub(r"^how (?:much|many (?:years|months)(?: of)?) |^(?:number of )?(?:years|months) of ", "", text)
    text = re.sub(r"\s+do you have\b", "", text)
    text = re.sub(r"\s+\(in (?:months|years)\)$", "", text)
    if re.fullmatch(r"(?:(?:total|overall) (?:professional |work )?|work )experience", text):
        return "total"
    if re.fullmatch(r"(?:total )?full time (?:work )?experience", text):
        return "full time"
    if re.fullmatch(r"(?:total )?internship experience", text):
        return "internship"
    if re.fullmatch(r"hands on (?:experience in )?(?:ml|deep learning)(?: ?(?:or|/|and) ?(?:ml|deep learning))?"
                    r"(?: experience)?(?: \(research, industry, or substantial academic projects\))?", text):
        return "hands on ml/deep learning"
    # A single named skill is distinct from general experience or combined scopes.
    skill = re.fullmatch(r"(?:experience (?:in|with|using) (.+)|(.+) experience)", text)
    if skill:
        subject = skill[1] or skill[2]
        if subject not in {"relevant", "prior", "previous", "professional", "industry", "general", "your"}:
            return "specific: " + subject
    return None


_NUM = r"\d+(?:\.\d+)?"
_UNIT = r"(?:months?|mos?|years?|yrs?)"


def _months(number, unit):
    return Decimal(number) * (12 if unit.startswith("y") else 1)


def duration_months(value, label):
    value = wording(value)
    match = re.fullmatch(rf"({_NUM})\s*({_UNIT})", value)
    if match:
        return _months(*match.groups())
    units = set(re.findall(r"\b(month|year)s?\b", label.lower()))
    if re.fullmatch(_NUM, value) and len(units) == 1:
        return _months(value, units.pop())
    return None


def range_contains(option, months, default_unit=""):
    text = wording(option).replace("–", "-").replace("—", "-").replace("−", "-")
    if text in {"none", "no experience", "no prior experience", "fresher"}:
        return months == 0
    text = re.sub(r"^none or ", "", text)
    pair = re.fullmatch(rf"({_NUM})\s*({_UNIT})?\s*(?:-|to)\s*({_NUM})\s*({_UNIT})?", text)
    if pair:
        a, au, b, bu = pair.groups()
        if not (au or bu or default_unit):
            return None
        low, high = _months(a, au or bu or default_unit), _months(b, bu or au or default_unit)
        return low <= months <= high if low <= high else None
    single = re.fullmatch(rf"(less than|under|below|more than|over|above|at least|up to|at most|<=|>=|<|>|≤|≥)?"
                          rf"\s*({_NUM})\s*(\+)?\s*({_UNIT})?\s*(\+|or more|or less)?", text)
    if not single:
        return None
    prefix, n, plus, unit, suffix = single.groups()
    if not (unit or default_unit) or (prefix and (plus or suffix)):
        return None
    limit = _months(n, unit or default_unit)
    operator = prefix or plus or suffix
    if operator in {"less than", "under", "below", "<"}:
        return months < limit
    if operator in {"more than", "over", "above", ">"}:
        return months > limit
    if operator in {"+", "or more", "at least", ">=", "≥"}:
        return months >= limit
    if operator in {"at most", "up to", "or less", "<=", "≤"}:
        return months <= limit
    return months == limit


def range_answer(label, facts, options):
    scope = experience_scope(label)
    if not scope or not options:
        return None, ""
    amounts = {}
    for key, value in facts.items():
        source = key.removeprefix("Form: ")
        if (key == "Years of work experience" or key.startswith("Form: ")) and experience_scope(source) == scope:
            if (months := duration_months(value, source)) is not None:
                amounts[key] = months
    if len(set(amounts.values())) != 1:
        return None, ""
    units = set(re.findall(r"\b(month|year)s?\b", label.lower()))
    default = units.pop() if len(units) == 1 else ""
    checks = [range_contains(o, next(iter(amounts.values())), default) for o in options]
    if None in checks or checks.count(True) != 1:
        return None, ""
    return options[checks.index(True)], "profile.json → " + " + ".join(amounts)


def contact_field(label):
    """Only complete personal field names match. Never search for substrings in a question."""
    name = wording(label).replace("_", " ")
    name = re.sub(r"\s*(?:\(optional\)|\[optional\]|\(required\))$", "", name).strip(" :")
    name = re.sub(r"^(?:(?:please )?(?:enter|provide|share) |what is |what's )?(?:your )?", "", name)
    return _CONTACT_NAMES.get(re.sub(r"\s*/\s*", " / ", name))


def intent(text):
    text = wording(clean_saved_label(text))
    if contact := contact_field(text):
        return contact
    if text in {"preferred first name", "preferred given name", "your preferred first name"}:
        return "Preferred first name"
    if re.fullmatch(r"(?:(?:can you|are you (?:able|available) to|available to) work |available for )full[ -]time", text):
        return "Available to work full-time"
    office = re.fullmatch(r"(?:available for onsite work in |(?:can you|are you able to) work "
                          r"(?:onsite in |from (?:our |the )?))([a-z]+)(?: office)?"
                          r"(?: (?:for the duration of|throughout) the internship)?", text)
    if office:
        return "onsite " + office[1]
    if re.fullmatch(r"(?:when (?:is the earliest you can|can you) (?:join|start)"
                    r"(?: (?:the |this )?(?:\d+(?:[-–]\d+)?[- ]month )?internship(?: program)?)?"
                    r"|(?:earliest|expected) (?:joining|start) date)", text):
        return "start date"
    if re.fullmatch(r"(?:what is your |what's your )?(?:highest |current )?"
                    r"(?:education(?:al)? (?:status|level)|level of education)", text):
        return "education level"
    if re.fullmatch(r"(?:what is your |your )?(?:graduation year|year of graduation)|"
                    r"when (?:will you|do you expect to) graduate", text):
        return "graduation year"
    return text


def semantic_answer(label, facts, options=()):
    if sensitive_question(label, options):
        return None, ""
    question = intent(label)
    candidates = {}
    if question in CONTACT_FIELDS and question in facts:
        candidates[question] = facts[question]
    if question == "graduation year" and "Graduation year" in facts:
        year = re.fullmatch(r"(20\d{2})(?: \(expected\))?", facts["Graduation year"], re.I)
        if year:
            candidates["Graduation year"] = year[1]
    for key, answer in facts.items():
        if not key.startswith(("Form: ", "Requirement: ")):
            continue
        if question in CONTACT_FIELDS and key.startswith("Requirement: "):
            continue  # A yes/no requirement is not a contact value.
        source = key.split(": ", 1)[1]
        if intent(source) == question:
            candidates[key] = answer

    if question == "start date":
        immediate = [key for key in facts if key.startswith(("Form: ", "Requirement: "))
                     and re.fullmatch(r"(?:start date: |available to start )?(?:immediate|immediately)"
                                      r"(?: / as soon as possible)?", wording(key.split(": ", 1)[1]))]
        if immediate and not facts.get("Availability") and all(facts[k] == "Yes" for k in immediate):
            matches = [o for o in options if re.fullmatch(
                r"immediate(?:ly)?(?:\s*/\s*(?:within )?\d+ days)?", wording(o))]
            if len(matches) == 1:
                candidates[immediate[0]] = matches[0]

    if question == "education level":
        degree = re.sub(r"[. ]", "", facts.get("Degree", "").lower())
        branch = wording(facts.get("Branch", ""))
        if degree in {"btech", "be", "bsc", "bachelor's"} and facts.get("Graduation year"):
            matches = []
            for option in options:
                match = re.fullmatch(r"(?:currently )?pursuing or completed (?:a )?bachelor's"
                                     r"(?: degree)?(?: in (ai/ml/cs|ai/machine learning/cs|ai/machine learning/computer science))?",
                                     wording(option))
                if match and (not match[1] or branch in {"artificial intelligence & data science",
                        "artificial intelligence and data science", "artificial intelligence",
                        "machine learning", "computer science"}):
                    matches.append(option)
            if len(matches) == 1:
                candidates["Degree + Branch + Graduation year"] = matches[0]

    if len(set(candidates.values())) != 1:
        return None, ""
    value = next(iter(candidates.values()))
    return value, "profile.json → " + " + ".join(candidates)
