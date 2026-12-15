"""Confirmed form answers must retain the scope of the original question."""
import pytest

from jobyukti.application_forms import resolve
from jobyukti.matching.form_answers import semantic_answer
from jobyukti.profile.model import empty_profile


@pytest.mark.parametrize("label", [
    "Website", "Your personal website", "Website (optional)", "Portfolio URL", "Portfolio / Website",
    "What is your website?", "Portfolio Website", "Personal website link", "Please share your portfolio",
])
def test_website_uses_confirmed_personal_portfolio(label):
    facts = {"Portfolio URL": "https://example.test/work"}
    value, source = semantic_answer(label, facts)
    assert value == facts["Portfolio URL"] and "Portfolio URL" in source


@pytest.mark.parametrize("label", [
    "Company website", "Previous employer website", "School website", "Website of your project",
    "Do you have a website?", "Website or LinkedIn", "Work sample", "URL", "Company portfolio",
])
def test_personal_website_is_not_an_answer_to_other_questions(label):
    assert semantic_answer(label, {"Portfolio URL": "https://example.test"}) == (None, "")


def test_contact_equivalence_keeps_preferred_name_separate_and_rejects_conflict():
    facts = {"First name": "Example", "Form: Preferred First Name": "Ex",
             "Form: Personal Website": "https://example.test/work", "Last name": "Candidate",
             "LinkedIn URL": "https://example.test/me"}
    assert semantic_answer("Preferred given name", facts)[0] == "Ex"
    assert semantic_answer("Given name", facts)[0] == "Example"
    assert semantic_answer("Family name", facts)[0] == "Candidate"
    assert semantic_answer("LinkedIn profile URL", facts)[0] == facts["LinkedIn URL"]
    assert semantic_answer("Website", facts)[0] == facts["Form: Personal Website"]
    assert semantic_answer("Preferred first name", {"First name": "Example"}) == (None, "")
    facts["Portfolio URL"] = "https://example.test/different"
    assert semantic_answer("Website", facts) == (None, "")


def test_equivalent_confirmations_and_conflicts():
    facts = {"Requirement: available for onsite work in Bengaluru": "Yes"}
    question = "Are you able to work from our Bangalore office?"
    answer, source = semantic_answer(question, facts)
    assert answer == "Yes" and "Bengaluru" in source
    assert semantic_answer("Can you work onsite in Pune?", facts)[0] is None
    assert semantic_answer("Are you able to work from our Bangalore office for the duration of the internship?", facts)[0] is None
    assert semantic_answer("Can you work onsite in Bangalore every weekend?", facts)[0] is None
    facts["Form: Can you work onsite in Bangalore?"] = "No"
    assert semantic_answer(question, facts)[0] is None
    assert semantic_answer("Are you available to work full-time?", {"Requirement: available for full time": "No"})[0] == "No"


def test_start_window_and_education_options():
    facts = {"Requirement: start date: immediate / as soon as possible": "Yes",
             "Degree": "B.Tech", "Branch": "Artificial Intelligence & Data Science",
             "Graduation year": "2027 (expected)"}
    start = "When is the earliest you can join the 3-6-month Internship program?"
    assert semantic_answer(start, facts, ["Immediate / 30 days", "Later"])[0] is None
    assert semantic_answer("Earliest start date", facts, ["Immediate", "Later"])[0] == "Immediate"
    assert semantic_answer(start, facts, ["Later"])[0] is None
    assert semantic_answer(start, facts, ["Immediate", "Immediately"])[0] is None
    assert semantic_answer("When do you expect to graduate?", facts)[0] == "2027"
    education = "What is your highest education status?"
    option = "Currently pursuing or completed Bachelor's in AI/ML/CS"
    assert semantic_answer(education, facts, ["Other", option])[0] == option
    assert semantic_answer(education, dict(facts, Branch="Finance"), [option])[0] is None
    assert semantic_answer(education, facts, ["Completed bachelor's degree"])[0] is None


@pytest.mark.parametrize("question", [
    "Have you trained or fine-tuned a neural network using PyTorch or JAX?",
    "Have you implemented a neural architecture from scratch?",
    "How much hands-on experience do you have in ML?",
    "Open-source contributions", "None of the above"])
def test_general_skills_do_not_establish_specific_evidence(question):
    assert semantic_answer(question, {"Skills": "Python, PyTorch, GitHub, ML",
                                      "Years of work experience": "0"}) == (None, "")


@pytest.mark.parametrize("confirmed,expires", [(None, None), ("2024-01-01", "2025-01-01")])
def test_unconfirmed_or_expired_is_not_reused(confirmed, expires):
    profile = empty_profile()
    profile["facts"]["Requirement: available for onsite work in Bengaluru"] = dict(
        value="Yes", confirmed_on=confirmed, expires_on=expires, source="Test")
    assert resolve("Can you work from our Bangalore office?", "combobox", profile) == (None, "")
