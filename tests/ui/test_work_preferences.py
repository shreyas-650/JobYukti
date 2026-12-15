from datetime import date, timedelta

import pytest
from streamlit.testing.v1 import AppTest

from jobyukti.application_forms import resolve
from jobyukti.profile.model import empty_profile, encode
from jobyukti.profile.store import read_profile
from jobyukti.storage import initialize_storage
from tests.ui.test_application_automation import MockBoard, fact, setup


def profile():
    p = empty_profile()
    p["facts"] = {k: fact(v) for k, v in {
        "Preferred work locations": "Bengaluru, Pune", "Willing to relocate": "No",
        "Preferred work types": "Office, Remote", "Available to work full-time": "Yes",
        "Available internship duration": "6 months", "Availability": "Immediately"}.items()}
    return p


@pytest.mark.parametrize("question", [
    "Can you relocate to Mumbai?", "Can you work full-time from Pune?", "Can you work weekends?",
    "Are you available to work full-time starting in July?", "Can you join by April 1?",
    "When can you join the 3-month internship?", "Can you commit to 5 months?",
    "Can you work at the Bengaluru office five days a week?", "Current city", "Can you work remotely?",
    "Can you work onsite in Bengaluru?", "Are you authorized to work full time?",
])
def test_different_conditions_stay_blank(question):
    assert resolve(question, "text", profile()) == (None, "")


def test_equivalent_work_questions_and_choices():
    p = profile()
    assert resolve("Are you open to relocation?", "radio", p, ["Yes", "No"])[0] == "No"
    assert resolve("Are you available for full time work?", "text", p)[0] == "Yes"
    assert resolve("How many months can you intern?", "number", p)[0] == "6"
    assert resolve("How long can you intern?", "text", p)[0] == "6 months"
    assert resolve("When can you start work?", "text", p)[0] == "Immediately"
    assert resolve("Preferred work mode", "checkbox_group", p, ["On-site", "Remote"])[0] == ["On-site", "Remote"]
    assert resolve("Preferred city", "multiselect", p, ["Bangalore", "Pune"])[0] == ["Bangalore", "Pune"]
    assert resolve("Preferred city", "select", p, ["Bangalore", "Pune"])[0] is None
    assert resolve("Preferred city", "multiselect", p, ["Bangalore", "Mumbai"])[0] is None
    assert resolve("Earliest start date", "date", p)[0] is None
    assert resolve("Earliest start date", "select", p, ["Immediate / 30 days", "Later"])[0] is None


def test_expiry_and_conflicts():
    p = profile()
    p["facts"]["Availability"] = fact((date.today()-timedelta(days=1)).isoformat())
    p["facts"]["Willing to relocate"]["confirmed_on"] = (date.today()-timedelta(days=90)).isoformat()
    p["facts"]["Requirement: available for full time"] = fact("No")
    for label in ["When can you join?", "Can you relocate?", "Can you work full time?"]:
        assert resolve(label, "text", p)[0] is None


@pytest.mark.parametrize("label, kind, options, expected", [
    ("Would you be willing to relocate?", "radio", ["Yes", "No"], "No"),
    ("Would you be willing to relocate to Pune?", "radio", ["Yes", "No"], None),
    ("Are you available full-time?", "text", [], "Yes"),
    ("Are you available full-time in May?", "text", [], None),
    ("When would you be able to join?", "text", [], "Immediately"),
    ("Internship duration (in months)", "number", [], "6"),
    ("How many months can you intern?", "select", ["3", "6"], "6"),
    ("How many months can you commit to this internship?", "select", ["3", "6 months"], "6 months"),
    ("How many months can you intern?", "select", ["6", "6 months"], None),
    ("How many months can you intern?", "select", ["3", "5"], None),
    ("Internship duration (weeks)", "number", [], None),
    ("Internship duration", "number", [], None),
])
def test_employer_wording_and_units(label, kind, options, expected):
    assert resolve(label, kind, profile(), options)[0] == expected


def test_work_conditions_outside_the_label(tmp_path):
    from jobyukti.application_forms import HostedForm
    _, job = setup(tmp_path, "Lever")
    board = MockBoard("Lever")
    board.html = """<form id="application-form">
    <label>Can you relocate?<input name="move" aria-describedby="city"></label>
    <small id="city">To Pune by January</small>
    <label>Can you work full-time?<input name="ordinary"></label>
    <h2>Weekend work in Chennai</h2>
    <label>Can you work full-time?<input name="weekend"></label>
    <button>Submit</button></form>"""
    with board.open() as page:
        fields = HostedForm(page, job).prepare(profile())
        assert [f["value"] for f in fields] == [None, "Yes", None]
    assert not board.posts


def test_work_section_persists_only_chosen_values(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "private"))
    tmp_path = tmp_path / "active"
    initialize_storage(tmp_path)
    p = empty_profile()
    p["facts"]["Requirement: available to work full-time"] = fact("Yes")
    p["facts"]["Requirement: available for a six-month internship"] = fact("Yes")
    (tmp_path / "profile.json").write_bytes(encode(p))
    app = AppTest.from_string("from pathlib import Path\nfrom jobyukti.ui.profile import render_profile\n"
                              + f"render_profile(Path({str(tmp_path)!r}))", default_timeout=40).run()
    next(w for w in app.text_input if w.label == "Preferred work locations").set_value("Pune, Chennai")
    next(w for w in app.multiselect if w.label == "Preferred work types").select("Hybrid").select("Office")
    next(w for w in app.checkbox if w.label.startswith("Use 6 months")).check()
    next(w for w in app.button if w.label == "Confirm and save work details").click().run()
    assert not app.error and not app.exception
    saved, _ = read_profile(tmp_path)
    assert saved["facts"]["Preferred work locations"]["value"] == "Pune, Chennai"
    assert saved["facts"]["Preferred work types"]["value"] == "Hybrid, Office"
    assert saved["facts"]["Available internship duration"]["value"] == "6 months"
    assert "Available to work full-time" not in saved["facts"]
    assert all(saved["facts"][k] == v for k, v in p["facts"].items())
