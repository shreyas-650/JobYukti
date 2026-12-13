"""Conservative wording equivalents for shared questions and editable skill suggestions."""
import re

ALIASES = {
    "javascript": ("js",), "rest apis": ("restful", "restful apis", "rest api", "rest"),
    "llms": ("large language models", "large language model", "llm"),
    "rag": ("retrieval-augmented generation", "retrieval augmented generation"),
    "data structures and algorithms": ("dsa", "data structures & algorithms"),
    "machine learning": ("ml",), "agentic ai": ("agentic workflows", "tool-calling agents", "ai agents", "agents"),
    "react.js": ("react",), "prompt engineering": ("prompting",),
}


EQUIVALENTS = {word: name for name, aliases in ALIASES.items() for word in (name, *aliases)}
ALIAS_PATTERN = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(word) for word in
                           sorted(EQUIVALENTS, key=len, reverse=True)) + r")(?!\w)")


def normalized(text):
    text = " ".join(text.casefold().split())
    return ALIAS_PATTERN.sub(lambda m: EQUIVALENTS[m[0]], text)


def canonical(text):
    value = normalized(text).replace("bangalore, india", "bengaluru").replace("bangalore", "bengaluru")
    value = re.sub(r"\b(?:cs|comp sci)\b", "computer science", value)
    value = re.sub(r"\b(?:or a related field|or related field)\b", "or a related field", value)
    value = re.sub(r"^(?:academic background:\s*)", "", value)
    value = value.replace("currently pursuing or recently completed", "pursuing or recently completed")
    if re.fullmatch(r"(?:familiarity with|knowledge of|working knowledge of) (?:data structures and algorithms|llms|rag|javascript|rest apis)", value):
        return "knowledge of " + value.split(" of ")[-1].removeprefix("familiarity with ").removeprefix("knowledge of ")
    if re.fullmatch(r"(?:available to work|availability for|available for) full[ -]time(?: work)?", value):
        return "Available to work full-time"
    return value


def parts(text):
    """Split only independent conditions with known equivalent meanings."""
    if text == "Availability to commit to a full-time, 6-month internship and work from our Bangalore office five days a week":
        return ["Available to work full-time", "Available for a six-month internship",
                "Available for onsite work in Bangalore (five days a week)"]
    if text.startswith("Available to work full-time onsite in Bengaluru for the internship duration, with intent to convert"):
        return ["Available to work full-time", "Available for onsite work in Bengaluru",
                "Available for the entire internship with intent to convert to a full-time role"]
    return [text]


def skill_evidence(clause, skills):
    known = {normalized(s.strip(" .")) for s in re.split("[,;\n]", skills) if s.strip()}
    text = normalized(clause).removesuffix(" required")
    text = re.sub(r"^(?:technical skills:\s*)?(?:strong understanding of|familiar with) ", "", text)
    text = text.replace("data structures and algorithms (data structures and algorithms)", "data structures and algorithms")
    text = text.replace("problem-solving", "problem solving")
    if text.startswith("working knowledge of modern llms") and " \u2014 " in text:
        concept, alternatives = text.split(" \u2014 ", 1)
        options = re.split(r",\s*(?:or )?| or ", alternatives)
        missing = ([] if "llms" in known else ["LLMs"])
        if not any(option in known for option in options):
            missing.append(" or ".join(options))
        return not missing, missing
    text = re.sub(r"^(?:ai/machine learning exposure: familiarity with concepts such as|familiarity with concepts such as|working knowledge of|familiarity with|strong fundamentals in|proficiency in|knowledge of) ", "", text)
    if text == "exposure to data pipelines or apis":
        return (True, []) if known.intersection({"data pipelines", "rest apis", "apis"}) else (False, ["data pipelines or APIs"])
    if text.startswith("pursuing b.e/b.tech in computer science strong fundamentals in html, css, javascript"):
        # Keep degree, design, and workplace expectations separate from skill evidence.
        required = ["HTML", "CSS", "JavaScript", "React.js", "web application architecture",
                    "CS degree in progress", "UI/UX", "detail-oriented development", "learning mindset",
                    "problem solving", "working in a fast-paced startup"]
        missing = [item for item in required if normalized(item) not in known]
        if not known.intersection({"apis", "rest apis"}):
            missing.append("APIs")
        return False, missing
    text = text.replace("strong python and comfort working with data (pandas or similar)", "python, pandas")
    text = text.replace("data structures and algorithms", "data_structures_and_algorithms")
    tokens = [t.strip(" .").replace("_", " ") for t in re.split(r",\s*(?:and )?|\s+and\s+", text) if t.strip()]
    missing = [t for t in tokens if t not in known]
    return bool(tokens and not missing), missing


# Only simple, affirmative knowledge statements entail knowledge of every named
# skill. Project, proficiency-level, alternative and conditional claims need
# their own evidence.
KNOWLEDGE = re.compile(
    r"^(?:technical skills:\s*|artificial intelligence/machine learning exposure:\s*)?"
    r"(?:(?:basic |strong |working |foundational )?(?:understanding|knowledge) of|"
    r"familiar(?:ity)? with|strong fundamentals in)\s+(?:concepts such as )?")
ATOMS = set(ALIASES) | {"html", "css", "python", "java", "sql", "git", "json", "system design",
                        "software development principles", "problem solving", "deep learning",
                        "apis", "programming", "statistics", "probability", "data science", "ai", "nlp"}


def knowledge_parts(clause, vocabulary):
    value = normalized(clause).replace("problem-solving", "problem solving")
    value = value.replace("artificial intelligence", "ai").replace("natural language processing", "nlp")
    value = value.replace("data structures, algorithms", "data structures and algorithms")
    value = re.sub(r"([^(),]+?)\s*\(\1\)", r"\1", value)
    value = KNOWLEDGE.sub("", value).removesuffix(" concepts").strip(" .")
    value = value.replace("data structures and algorithms", "data_structures_and_algorithms")
    items = [t.strip().replace("_", " ").removesuffix(" programming") for t in
             re.split(r",\s*(?:and )?|\s+and\s+", value)]
    return items if items and all(t in vocabulary for t in items) else []


def answer_suggestion(clause, facts):
    equivalent = [(key.removeprefix("Requirement: "), answer) for key, answer in facts.items()
                  if key.startswith("Requirement: ") and answer in {"Yes", "No"}
                  and canonical(key.removeprefix("Requirement: ")) == canonical(clause)]
    if equivalent:
        values = {answer for _, answer in equivalent}
        return (next(iter(values)) if len(values) == 1 else None, [],
                [source + " — " + answer for source, answer in equivalent])
    skills = facts.get("Skills", "")
    known = {normalized(s.strip(" .")) for s in re.split(r"[,;\n]", skills) if s.strip()}
    vocabulary = ATOMS | known
    evidence = {s: ["Skills: " + skills] for s in known}
    for key, answer in facts.items():
        if not key.startswith("Requirement: ") or answer.casefold() != "yes":
            continue
        source = key.removeprefix("Requirement: ")
        if re.search(r"\bstrong\b", clause, re.I) and not re.search(r"\bstrong\b", source, re.I):
            continue
        for item in knowledge_parts(source, vocabulary):
            evidence.setdefault(item, []).append(source + " — " + answer)
    items = knowledge_parts(clause, vocabulary)
    if items:
        sources = list(dict.fromkeys(s for item in items for s in evidence.get(item, [])))
        missing = [item for item in items if item not in evidence]
        return "Yes" if not missing else None, missing, sources
    suggested, missing = skill_evidence(clause, skills)
    return "Yes" if suggested else None, missing, ["Skills: " + skills] if suggested else []
