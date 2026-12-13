import pytest
from jobyukti.matching.questions import answer_suggestion, skill_evidence
from jobyukti.matching.criteria import question_key
from jobyukti.matching.engine import evaluate
from tests.matching.test_matching import listing, candidate


@pytest.mark.parametrize("clause,skills", [
    ("JS", "JavaScript"), ("RESTful", "REST APIs"), ("large language models", "LLMs"),
    ("retrieval-augmented generation", "RAG"), ("DSA", "data structures and algorithms"),
    ("HTML, CSS and JS", "HTML, CSS, JavaScript"),
])
def test_complete_skill_match(clause, skills):
    assert skill_evidence(clause, skills) == (True, [])


def test_partial_skill_match():
    assert skill_evidence("HTML, CSS and JavaScript", "JavaScript, HTML") == (False, ["css"])
    assert not skill_evidence("Built production systems with JS", "JavaScript")[0]


def test_shared_answer_requires_explicit_confirmation():
    p = candidate()
    jobs = [listing("Intern", "Requirements: " + c) for c in ("Knowledge of JS", "Familiarity with JavaScript")]
    assert all(evaluate(job, p).status == "Needs review" for job in jobs)
    p["facts"][question_key("Knowledge of JS")] = dict(p["facts"]["Skills"], value="Yes")
    assert [evaluate(job, p).status for job in jobs] == ["Eligible", "Needs review"]
    assert answer_suggestion("Familiarity with JavaScript", {"Requirement: knowledge of js": "Yes"}) == (
        "Yes", [], ["knowledge of js — Yes"])


def test_compounds_only_imply_their_confirmed_parts():
    facts = {"Requirement: knowledge of DSA and JS": "Yes"}
    assert answer_suggestion("Basic knowledge of DSA", facts)[0] == "Yes"
    assert answer_suggestion("Strong fundamentals in DSA", facts)[0] is None
    proposal, missing, sources = answer_suggestion("HTML, CSS and JavaScript", facts)
    assert proposal is None and missing == ["html", "css"] and sources == ["knowledge of DSA and JS — Yes"]
    assert answer_suggestion("Working knowledge of JS", {"Requirement: JS or Python": "Yes"})[0] is None
    assert answer_suggestion("Built production systems with JS", facts)[0] is None
    assert answer_suggestion("Knowledge of JS", {"Requirement: familiarity with Javascript": "No"})[0] == "No"

@pytest.mark.parametrize("clause,skills", [
    ("Familiar with RAG, AI agents and LLMs", "RAG, tool-calling agents, large language models"),
    ("Working knowledge of REST, ML and React", "REST APIs, machine learning, React.js"),
    ("DSA (Data Structures & Algorithms) and problem-solving", "data structures and algorithms, problem solving"),
    ("Working knowledge of modern LLMs — prompting, fine-tuning, retrieval, agents, or evaluation", "LLMs, prompt engineering"),
])
def test_skill_parts_and_alternatives(clause, skills):
    assert skill_evidence(clause, skills) == (True, [])


def test_missing_part_blocks_suggestion():
    assert skill_evidence("REST, JSON and Git", "REST APIs, Git") == (False, ["json"])
    assert not skill_evidence("Working knowledge of modern LLMs — prompting or evaluation", "LLMs")[0]

def test_saved_drivetrain_wording():
    assert skill_evidence("AI/ML Exposure: Familiarity with concepts such as RAG, Agentic AI, and LLMs",
                          "RAG, tool-calling agents, LLMs") == (True, [])
