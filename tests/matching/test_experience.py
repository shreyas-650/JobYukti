import pytest

from jobyukti.matching.experience import assess, normalize
from jobyukti.matching.criteria import criteria


@pytest.mark.parametrize("text,minimum,maximum,kind", [
    ("2+ years", 2, None, "any"), ("minimum 2 yrs", 2, None, "any"),
    ("at least two years of experience", 2, None, "any"),
    ("0-2 years of experience", 0, 2, "any"), ("two to four yrs", 2, 4, "any"),
    ("between one and three years", 1, 3, "any"), ("up to 2 years", 0, 2, "any"),
    ("12 months of work experience", 1, None, "any"), ("2.5 years in Python", 2.5, None, "domain-specific"),
    ("minimum 2 years of internship experience", 2, None, "internship"),
    ("2 years of experience or equivalent", 2, None, "any"),
    ("no prior experience required", 0, None, "any"), ("previous internship", 0, None, "internship"),
])
def test_numeric_forms(text, minimum, maximum, kind):
    requirement, = normalize(text)
    assert (requirement.min_years, requirement.max_years, requirement.type) == (minimum, maximum, kind)
    assert any(criteria(text))


def test_equivalence_is_not_a_hard_rejection():
    text = "2 years of experience or equivalent"
    assert assess(normalize(text), {"Years of work experience": "0"}, text) is None


def test_optional_and_domain_rules():
    assert not list(criteria("Preferred qualifications: 3 years of work experience."))
    requirement = normalize("2 years in sales")
    assert assess(requirement, {"Years of work experience": "0"}, "2 years in sales") is False
    assert assess(requirement, {"Years of work experience": "4"}, "2 years in sales") is None


def test_finder_defaults_do_not_treat_titles_as_proof_of_fit():
    from jobyukti.ui.finder import fresher_fit, relevant
    job = dict(title="Backend Engineering Intern", description="Preferred: 2 years in Python.")
    assert fresher_fit(job) and relevant(job)
    assert not fresher_fit(dict(job, description="Minimum two years of experience."))
    assert not fresher_fit(dict(job, description="Class of 2025 only."))
    assert fresher_fit(dict(job, title="Software engineer", description="Class of 2027 only."))
    assert not relevant(dict(job, title="AI Content Intern"))
    assert list(criteria("2 years required, 4 years preferred.")) == ["2 years required"]
