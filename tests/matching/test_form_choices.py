"""One assertion per expected field. No browser or employer access."""
from datetime import date, timedelta
import json

import pytest

from jobyukti.application_forms import resolve
from jobyukti.matching.form_answers import choice_fact
from jobyukti.profile.model import decode, empty_profile, encode


def example(key, value, *, days=0):
    profile = empty_profile()
    profile["facts"][key] = dict(value=value, source="Test", expires_on=None,
                                 confirmed_on=(date.today() - timedelta(days=days)).isoformat())
    return profile


ML = "How much hands-on experience do you have in deep learning or ML (research, industry, or substantial academic projects)"
RANGES = ["None or less than 6 months", "6-12 months", "1-2 years", "2-3 years", "3+ years"]


def cases():
    for months, expected in [(0, 0), (5, 0), (6, 1), (11, 1), (12, None), (13, 2), (24, None), (36, None)]:
        yield example("Form: " + ML, f"{months} months"), ML, "combobox", RANGES, (
            RANGES[expected] if expected is not None else None)
    for value, choices, expected in [
        ("6 months", ["Less than 6 months", "More than 6 months"], None),
        ("6 months", ["0–5 months", "1+ years"], None),
        ("6 months", ["0-5 months", "6 months to 1 year"], "6 months to 1 year"),
        ("1 year", ["At most 12 months", "> 12 months"], "At most 12 months"),
        ("1.5 years", ["<1 year", "12–24 months", "Over 2 years"], "12–24 months"),
        ("2 years", ["More than 1 year", "Under 1 year"], "More than 1 year"),
        ("36 months", ["Less than 3 years", "3+ years"], "3+ years"),
        ("1 year", ["Less than 1 year", "12 months+"], "12 months+"),
        ("6 months", ["6-12 months", "6-12 months"], None),
        ("6 months", ["Unknown band", "6-12 months"], None),
        ("6", RANGES, None),
    ]:
        yield example("Form: " + ML, value), ML, "select", choices, expected
    scopes = ["Total work experience", "Full-time experience", "Internship experience",
              "Experience with React", "Python experience", "General AI experience", ML]
    for source in scopes:
        for target in scopes:
            yield example("Form: " + source, "6 months"), target, "radio", RANGES, (
                "6-12 months" if target == source else None)
    yield example("Years of work experience", "0"), "Total work experience", "select", RANGES, RANGES[0]
    yield example("Years of work experience", "2"), "Full-time experience", "select", RANGES, None
    yield example("Form: Experience", "6 months"), ML, "select", RANGES, None
    yield example("Form: Experience", "6 months"), "Experience", "select", RANGES, None
    yield example("Form: React experience", "6 months"), "Experience with React", "select", RANGES, RANGES[1]
    for days in (89, 90, 91):
        yield example("Form: " + ML, "6 months", days=days), ML, "select", RANGES, RANGES[1] if days < 90 else None
    for field in ("Website", "Personal Website", "Portfolio Website"):
        url = "https://example.test/portfolio"
        yield example("Portfolio URL", url), field, "text", [], url
        for key, url in (("LinkedIn URL", "https://linkedin.com/in/test"), ("GitHub URL", "https://github.com/test")):
            yield example(key, url), field, "url", [], None
            yield example("Portfolio URL", url), field, "url", [], None
    for field in ("Company Website", "Current Employer Website", "Project Website", "College website"):
        yield example("Portfolio URL", "https://example.test"), field, "text", [], None
    for label in ("I consent", "I confirm these statements", "I agree to the terms", "Legal declaration",
                  "Work authorisation", "Do you need visa sponsorship?", "Are you eligible to work in India?",
                  "Gender", "Ethnicity", "Veteran status", "Disability status", "Do you work for Acme?",
                  "Have you worked at this company?", "Would you join our company?", "Your nationality"):
        p = empty_profile()
        p["facts"]["Choice: " + label] = choice_fact(["Yes", "No"], ["Yes"], False)
        yield p, label, "radio", ["Yes", "No"], None
    question = "Which projects are public?"
    options = ["Source code", "Papers", "None of the above"]
    p = empty_profile()
    p["facts"]["Choice: " + question] = choice_fact(options, options[:2], True)
    for new in (options, options[::-1], options[:2], options + ["Blogs"], ["Other", "Papers", options[2]]):
        yield p, question, "checkbox_group", new, options[:2] if sorted(new) == sorted(options) else None
    yield p, question + " (company work)", "checkbox_group", options, None
    yield p, question, "radio", options, None
    yield example("Form: Preferred language", "Python"), "Preferred language", "select", ["Python", "Rust"], None
    p = empty_profile()
    p["facts"]["Choice: Preferred language"] = choice_fact(["Rust", "Python"], ["Python"], False)
    yield p, "Preferred language", "select", ["Rust", "Python"], "Python"
    yield p, "Preferred language", "radio", ["Rust", "Python", "C"], None


@pytest.mark.parametrize("profile,label,kind,options,expected", list(cases()))
def test_one_field(profile, label, kind, options, expected):
    actual, source = resolve(label, kind, decode(encode(profile)), options, employer="Acme")
    assert actual == expected
    assert bool(source) == (expected is not None)


def test_undated_experience_and_expired_selections():
    profile = example("Form: " + ML, "6 months")
    del profile["facts"]["Form: " + ML]["confirmed_on"]
    old = decode(json.dumps(profile))
    assert old["facts"]["Form: " + ML]["confirmed_on"] is None
    assert resolve(ML, "combobox", old, RANGES) == (None, "")
    profile["facts"]["Choice: " + ML] = dict(choice_fact(RANGES, [RANGES[1]], False),
        confirmed_on=(date.today() - timedelta(days=90)).isoformat())
    assert resolve(ML, "combobox", profile, RANGES) == (None, "")
    with pytest.raises(ValueError):
        choice_fact(["A", "None of the above"], ["A", "None of the above"], True)
