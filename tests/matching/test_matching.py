"""Hand-labeled representative job requirements using one synthetic confirmed profile."""

import pytest

from jobyukti.matching.engine import evaluate
from jobyukti.matching.actions import read_actions, set_action
from jobyukti.profile.model import empty_profile


LABELS = [
    ("Graduate developer", "Class of 2027 only.", "Eligible"),
    ("Graduate engineer", "Class of 2026 only.", "Ineligible"),
    ("Campus developer", "Graduation year: 2026-2028.", "Eligible"),
    ("Research intern", "Pursuing a B.Tech in Computer Science.", "Eligible"),
    ("Research scientist", "PhD required.", "Needs review"),
    ("Software engineer", "Minimum 3 years of experience.", "Ineligible"),
    ("Junior engineer", "1 year of experience required.", "Eligible"),
    ("Engineering intern", "No experience required. Preferred: Java.", "Eligible"),
    ("Backend engineer", "Python required. Preferred: Go.", "Needs review"),
    ("ML engineer", "Java required. Preferred: Python.", "Needs review"),
    ("Data intern", "Minimum CGPA of 8.5/10.", "Ineligible"),
    ("Campus intern", "CGPA: 7.5/10 required. No active backlogs.", "Eligible"),
    ("Summer intern", "Available for 6 months.", "Ineligible"),
    ("Data engineer", "Available for 3 months.", "Eligible"),
    ("Platform intern", "Start by 2027-01-01.", "Ineligible"),
    ("Web intern", "Available by 2027-03-01.", "Eligible"),
    ("Support engineer", "Must be authorized to work in India.", "Eligible"),
    ("Systems engineer", "Must be authorized to work in Canada.", "Needs review"),
    ("Associate", "Relevant professional background desirable.", "Needs review"),
    ("Analyst", "", "Needs review"),
    ("Engineering trainee", "Preferred: Python.", "Needs review"),
    ("Design intern", "Python required. Application fee applies.", "Needs review"),
    ("Engineering fellow", "Graduating in 2027. Must have a prior internship.", "Needs review"),
    ("Product engineer", "Minimum 4 years of experience. Preferred: Python.", "Ineligible"),
]


def candidate():
    p = empty_profile()
    values = {"Graduation year": "2027 (expected)", "Degree": "B.Tech", "Branch": "Computer Science",
              "Skills": "Python, SQL", "Experience": "1 year", "Academic results": "8.0/10, no active backlogs",
              "Available internship duration": "3 months", "Availability": "2027-02-01", "Work authorization": "India"}
    p["facts"] = {k: dict(value=v, source="Fixture", confirmed_on="2025-01-01", expires_on=None) for k,v in values.items()}
    return p


def listing(title, text):
    return dict(title=title, description=text, full_text=text, full_text_verified=True, employer="Enterpret", status="Open",
                url="https://job-boards.greenhouse.io/enterpret/jobs/1")


@pytest.mark.parametrize("title,description,expected", LABELS)
def test_label(title, description, expected):
    from datetime import date
    match = evaluate(listing(title, description), candidate(), today=date(2026, 12, 11))
    assert match.status == expected
    assert match.reasons or match.warnings


def test_expiry_preferences_and_risk():
    p = candidate()
    job = listing("Software engineer", "Python required.")
    p["preferences"]["Preferred roles"] = "Software engineer"
    assert evaluate(job, p, 2, 5).score == 7
    p["facts"]["Skills"]["expires_on"] = "2025-01-02"
    assert evaluate(job, p).status == "Needs review"
    job["url"] = "https://bit.ly/link?redirect=https://example.org"
    assert len(evaluate(job, p).warnings) == 2
    p["preferences"]["Excluded employers"] = "Enterpret"
    assert evaluate(job, p).status == "Ineligible"


def test_activity_is_separate_and_reversible(tmp_path):
    for key in ("board/1", "board/2"):
        set_action(tmp_path, key, "Saved")
    set_action(tmp_path, "board/1", "Applied manually")
    assert read_actions(tmp_path) == {"board/1":"Applied manually", "board/2":"Saved"}
    set_action(tmp_path, "board/2", "Skipped")
    set_action(tmp_path, "board/2", "No action")
    assert read_actions(tmp_path) == {"board/1":"Applied manually"}


def test_optional_section_does_not_disqualify():
    job = listing("Intern", "Python required. Preferred qualifications: Java. 4 years of experience.")
    match = evaluate(job, candidate())
    assert match.reasons == ["Confirm requirement: Python required"]


def test_percent_and_missing_academic_scale():
    p = candidate()
    job = listing("Intern", "At least 80% marks required.")
    assert evaluate(job, p).status == "Needs review"
    p["facts"]["Academic results"]["value"] = "75%"
    assert evaluate(job, p).status == "Ineligible"


def test_completed_degree_does_not_prove_current_enrollment():
    p = candidate()
    p["facts"]["Graduation year"]["value"] = "2022"
    assert evaluate(listing("Intern", "Pursuing a B.Tech."), p).status == "Needs review"


def test_fee_warning_with_unrelated_negation():
    match = evaluate(listing("Intern", "No experience needed but an application fee applies."), candidate())
    assert match.warnings


def test_experience_range_and_explicit_minimum():
    p = candidate()
    for rule in ["Must have 3 years of experience.", "3-5 years of experience required."]:
        assert evaluate(listing("Engineer", rule), p).status == "Ineligible"


def test_optional_sections_and_shared_confirmations():
    from jobyukti.matching.criteria import question_key
    p = candidate()
    for text in ["Python required. Nice to have: 9 years of experience.",
                 "Qualifications: Python. Preferred qualifications: Ruby required.",
                 "We make software. Python required. Java preferred."]:
        assert all("python" in reason.lower() for reason in evaluate(listing("Intern", text), p).reasons)
    job = listing("Intern", "Requirements: Built a production service.")
    key = question_key("Built a production service")
    p["facts"][key] = dict(value="Yes", confirmed_on="2025-01-01", source="Self", expires_on=None)
    assert evaluate(job, p).status == "Eligible"
    p["facts"][key]["value"] = "No"
    assert evaluate(job, p).status == "Ineligible"

@pytest.mark.parametrize("soft", ["Communication", "Teamwork", "Problem-solving", "Ownership"])
def test_soft_skills_never_gate(soft):
    job = listing("Intern", f"Requirements: {soft} required.")
    assert evaluate(job, candidate()).status == "Needs review"
    job["full_text"] = job["description"] = f"Requirements: {soft} and 3 years of work experience required."
    assert evaluate(job, candidate()).status == "Ineligible"

@pytest.mark.parametrize("rule, expected", [
    ("2 years of backend development", False),
    ("6 months of internship experience", False),
    ("experience with backend development", None),
])
def test_zero_total_bounds_specialized_experience(rule, expected):
    from jobyukti.matching.experience import assess, normalize
    assert assess(normalize(rule), {"Years of work experience": "0"}, rule) is expected


def test_india_location_and_shared_role():
    from jobyukti.ui.finder import in_india, role_key
    job = {"employer": "A", "title": "Engineer", "location": "Remote - India"}
    us = dict(job, location="United States")
    assert in_india(job) and not in_india(us)
    assert role_key(job) == role_key(us)

@pytest.mark.parametrize("heading", ["Responsibilities", "Duties and responsibilities", "What You\u2019ll Do"])
def test_duties_do_not_gate(heading):
    from jobyukti.matching.criteria import criteria
    assert list(criteria(f"{heading}: Must lead a team. Requirements: Python.")) == ["Python"]


def test_clo_communication_is_not_mandatory():
    job = listing("Intern", "Requirements: Clear written English communication, and the habit of asking for help early.")
    assert evaluate(job, candidate()).status == "Needs review"

def test_restricted_institution_requires_confirmed_school():
    p = candidate()
    job = listing("Intern", "Eligibility: From IIT / NIT / IIIT only.")
    assert evaluate(job, p).status == "Needs review"
    p["facts"]["Institution"] = dict(p["facts"]["Branch"], value="Sandip Institute of Technology and Research Centre")
    assert evaluate(job, p).status == "Ineligible"


def test_full_time_and_onsite_are_separate_checks():
    job = dict(listing("Developer", "Python required."), type="Full time", workplace="onsite", location="Bangalore")
    match = evaluate(job, candidate())
    assert match.status == "Needs review"
    assert len([r for r in match.reasons if r.startswith("Confirm requirement: Available")]) == 2

def test_missing_full_text_blocks_eligibility():
    job = listing("Intern", "Class of 2027 only.")
    assert evaluate(dict(job, full_text_verified=False), candidate()).status == "Needs review"
    assert evaluate(dict(job, full_text=""), candidate()).status == "Needs review"
