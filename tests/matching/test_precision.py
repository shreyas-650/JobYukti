import pytest

from jobyukti.matching.criteria import criteria


@pytest.mark.parametrize("section", [
    "Benefits", "Perks", "About us", "Company culture", "Responsibilities",
    "Nice to have", "Why join us", "Recruitment fraud alert",
])
def test_excluded_section_cannot_supply_requirements(section):
    assert list(criteria(f"{section}: Minimum two years of experience. Requirements: Python.")) == ["Python"]


@pytest.mark.parametrize("text", [
    "An MBA is preferred.", "SQL is a bonus.", "Java is a plus.",
    "Familiarity with cloud is an advantage.", "Graduates are welcome to apply.",
    "Freshers may also apply.", "Only candidates meeting this academic benchmark will be considered.",
    "A.", "1.", "You close loops, meet timelines, and keep things running smoothly.",
    "Takes initiative and follows through.", "Ability to take feedback positively.",
    "Highly organised and detail-oriented.", "You care about the quality of your work.",
    "Comfortable operating in ambiguity and a fast-moving startup environment.",
    "Ability to work independently and as part of a team.", "A love for games.",
    "This role offers an opportunity to gain experience in sales.",
    "An interest in software development and emerging technologies.",
    "We are committed to an inclusive and diverse team. Applicants only - recruiting agencies do not contact.",
    "During the internship, candidates may gain practical exposure to: Building data pipelines.",
    "Other.", "About the Work.", "A box that's slightly off bothers you.",
    "You don't need a perfect resume or previous sales experience.",
    "Class projects and personal projects all count.",
])
def test_nonblocking_patterns_under_qualifications(text):
    assert not list(criteria("Qualifications:\n" + text))


def test_required_and_optional_without_heading():
    assert list(criteria("Python is required. Cloud experience is preferred.")) == ["Python is required"]


def test_numbered_skills_and_real_cohort_restriction_survive():
    assert list(criteria("Requirements:\n1. SQL\nBenefits:\nFree lunch.\nNOTE: Please apply only if graduating in 2027.")) == [
        "SQL", "NOTE: Please apply only if graduating in 2027"]

def test_markdown_sections_and_trailing_preference():
    text = "### Requirements\nPython\nA portfolio preferred\n**Strongly Preferred**\nSQL\n### Candidate Profile\nJava"
    assert list(criteria(text)) == ["Python", "Java"]

def test_heading_word_in_duty_does_not_end_section():
    text = "Responsibilities:\nDesign to meet product requirements\nDeliver training\nQualifications:\nSQL"
    assert list(criteria(text)) == ["SQL"]

@pytest.mark.parametrize("text", [
    "About the Work", "Interest in setting HR processes", "Is consistent and disciplined.",
    "You sweat the details.", "When a batch is yours, you finish it.",
    "You follow guidelines closely.", "You're precise and patient.",
    "Openness to learning and exploring new technologies.", "Is target-driven.",
    "As the first point of contact for our users, you will deliver solutions.",
    "Applicants may also apply.", "Ability to work in a fast-paced startup.",
    "LearnS quickly and acts on feedback.", "Wants to understand how businesses work.",
    "Detail-oriented and comfortable managing tasks.", "You don't need a perfect resume.",
    "Communication & Influence: exceptional communication skills.",
    "Ability to communicate with different departments.", "A portfolio preferred.",
])
def test_personal_traits_and_nonconditions(text):
    assert list(criteria("Qualifications:\n" + text)) == []

def test_mandatory_word_inside_an_excluded_section_is_not_a_heading():
    text = "Responsibilities:\nMentor students who must have Python experience.\nQualifications:\nSQL"
    assert list(criteria(text)) == ["SQL"]


@pytest.mark.parametrize("condition", ["Immediate start", "Must join by 15 January", "Available from 1 March",
                                      "Start Date: Immediate / As soon as possible", "Joining date: January 10"])
def test_joining_condition_blocks_and_preference_does_not(condition):
    from jobyukti.matching.engine import evaluate
    from tests.matching.test_matching import listing, candidate
    text = "Details\nStipend: INR 20000\n" + condition + "\nRequirements:\nNo experience required"
    assert any(condition in reason for reason in evaluate(listing("Intern", text), candidate()).reasons
               if reason.startswith("Confirm requirement:"))
    assert condition not in list(criteria("Nice to Have:\n" + condition))


def test_field_boundaries_and_optional_tags():
    text = ("Requirements:\nPython\nNice to have:\nTensorFlow\nSkills\nPython\nTensorFlow\n"
            "Salary:\n5000\nExperience:\nNo experience required")
    assert list(criteria(text)) == ["Python", "No experience required"]


def test_note_office_and_term_within_compensation():
    text = ("Responsibilities:\nBuild software\nNote:\nWork from our office 4 days a week\n"
            "Compensation and Benefits\nThis is a 3-month remote internship.")
    assert list(criteria(text)) == ["Work from our office 4 days a week", "3-month remote internship"]
