"""Match confirmed employment details only within their original scope."""
import re

from jobyukti.profile.model import PAY_ROLES


def role_type(job):
    title = job.get("title", "").lower()
    types = {r for r in PAY_ROLES if r.lower().replace("-", " ") ==
             (job.get("type") or "").lower().replace("-", " ").strip()}
    for role in PAY_ROLES:
        pattern = r"intern(?:ship)?" if role == "Internship" else role.lower().replace("-", "[- ]")
        if re.search(rf"\b{pattern}\b", title):
            types.add(role)
    return next(iter(types)) if len(types) == 1 else ""


def detail(label):
    name = re.sub(r"^(?:(?:what is|please enter|please provide) )?(?:your )?", "", label)
    if name in {"current employer", "current company", "current company name", "current employer name"}:
        return "Current employer"
    if name in {"current title", "current job title", "current designation", "current position"}:
        return "Current job title"
    if name in {"employment status", "current employment status", "are you currently employed"}:
        return "Employment status"
    if re.fullmatch(r"(?:current )?notice period(?: \(?(?:in )?days\)?)?", name):
        return "Notice period"
    if re.search(r"\b(?:pay|salary|ctc|stipend|compensation|remuneration|earnings)\b", label):
        return "Pay"
    return None


def pay_key(label, facts, records, role):
    # Reject unspecified units, scales, mixed periods, ranges and qualifiers.
    text = re.sub(r"[(),/]+", " ", label)
    text = re.sub(r"^(?:what is |please enter )?(?:your )?", "", text)
    tokens = text.split()
    types = [t for t in tokens if t in ("expected", "desired", "current")]
    bases = [t for t in tokens if t in ("ctc", "salary", "stipend")]
    if len(types) != 1 or len(bases) != 1:
        return None
    key = "Current pay" if types[0] == "current" else "Expected pay"
    if key not in facts:
        return None
    record = records[key]
    if role != record["role"] or bases[0] != record["basis"].lower():
        return None
    for token in (types[0], bases[0], record["currency"].lower()):
        if token not in tokens:
            return None
        tokens.remove(token)
    period = " ".join(t for t in tokens if t != "in")
    periods = {"Monthly": {"monthly", "per month", "month"},
               "Yearly": {"annual", "yearly", "per annum", "per year", "year"}}
    return key if period in periods[record["period"]] else None


def employment_answer(label, key, facts, records, role, options, kind):
    if key == "Pay":
        key = pay_key(label, facts, records, role)
    if not key or kind not in {"text", "textarea", "number", "select", "combobox", "radio"}:
        return None, ""
    value = facts.get(key)
    if key in {"Current employer", "Current job title"}:
        if not value and key not in records:
            legacy = [k for k in facts if k.startswith("Form: ") and k[6:].casefold() == label]
            if len(legacy) == 1:
                key = legacy[0]
                value = facts[key]
        if facts.get("Employment status") == "Not employed" and (value or "").lower() not in {
                "not applicable", "not employed", "n/a"}:
            return None, ""
    if label == "are you currently employed":
        value = {"Employed": "Yes", "Not employed": "No"}.get(value)
    if not value:
        return None, ""
    if key == "Notice period" and "days" in label and value.split()[0].isdigit():
        value = value.split()[0]
    if kind == "number" and not re.fullmatch(r"\d+(?:\.\d+)?", value):
        return None, ""
    if kind in {"select", "radio", "combobox"}:
        matches = [o for o in options if o.strip().casefold() == value.casefold()]
        if len(matches) != 1:
            return None, ""
        value = matches[0]
    return value, "profile.json → " + key
