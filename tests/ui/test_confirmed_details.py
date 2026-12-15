"""Confirmed details, ambiguous choices and draft safety on local forms."""
from datetime import date, timedelta

import pytest
from streamlit.testing.v1 import AppTest

from jobyukti.application_forms import resolve
from jobyukti.application_queue import INPUT, prepare
from jobyukti.matching.employment import role_type
from jobyukti.matching.form_answers import form_facts
from jobyukti.profile.model import decode, encode, empty_profile
from jobyukti.profile.store import read_profile
from jobyukti.storage import initialize_storage
from tests.ui.test_application_automation import fact, setup, MockBoard
from jobyukti.ui.wording import display_text


def test_profile_employment_confirmation_and_expiry(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    tmp_path = tmp_path / "data"
    initialize_storage(tmp_path)
    app = AppTest.from_string("from pathlib import Path\nfrom jobyukti.ui.profile import render_profile\n"
                              f"render_profile(Path({str(tmp_path)!r}))", default_timeout=30).run()
    def choose(widgets, label):
        return next(w for w in widgets if w.label == label)
    assert choose(app.selectbox, "Employment status").value is None
    choose(app.text_input, "Current employer").set_value("Example")
    choose(app.text_input, "Current job title").set_value("Developer")
    choose(app.text_input, "Notice period").set_value("14")
    choose(app.selectbox, "Employment status").set_value("Employed")
    choose(app.button, "Save employment details").click().run()
    assert not read_profile(tmp_path)[0]["facts"]
    choose(app.checkbox, "I confirm the employment and pay details I changed.").check()
    choose(app.button, "Save employment details").click().run()
    assert not app.exception and not app.error
    p, _ = read_profile(tmp_path)
    assert resolve("Current company", "text", p)[0] == "Example"
    assert resolve("Current designation", "text", p)[0] == "Developer"
    assert resolve("Notice period (in days)", "number", p)[0] == "14"
    assert resolve("Are you currently employed?", "radio", p, ["Yes", "No"])[0] == "Yes"
    assert len(form_facts(p, date.today()+timedelta(days=89))) == 4
    assert not form_facts(p, date.today()+timedelta(days=90))
    p["facts"]["Employment status"] = fact("Not employed")
    assert resolve("Current company", "text", p)[0] is None
    assert resolve("Are you currently employed?", "radio", p, ["Yes", "No"])[0] == "No"
    p["facts"]["Current employer"] = fact("Not applicable")
    assert resolve("Current employer", "text", p)[0] == "Not applicable"
    assert resolve("Current employer website", "text", p)[0] is None


@pytest.mark.parametrize("question,role,expected", [
    ("Expected monthly stipend (INR)", "Internship", "20000"),
    ("What is your expected stipend in INR per month?", "Internship", "20000"),
    ("Expected monthly stipend (USD)", "Internship", None),
    ("Expected yearly stipend (INR)", "Internship", None),
    ("Expected monthly salary (INR)", "Internship", None),
    ("Expected monthly stipend (INR)", "Full-time", None),
    ("Expected monthly stipend (INR)", "", None),
    ("Current monthly stipend (INR)", "Internship", None),
    ("Expected stipend", "Internship", None),
    ("Expected monthly stipend (INR in thousands)", "Internship", None),
    ("Expected monthly stipend in INR or USD", "Internship", None),
])
def test_pay_is_scoped(question, role, expected):
    p = empty_profile()
    p["facts"]["Expected pay"] = dict(fact("20000"), basis="Stipend", role="Internship",
                                      currency="INR", period="Monthly")
    p["facts"]["Form: " + question] = fact("999")
    assert resolve(question, "text", decode(encode(p)), role=role)[0] == expected
    assert "Expected pay" not in form_facts(p, date.today()+timedelta(days=90))
    assert role_type({"title": "Research Intern"}) == "Internship"
    assert not role_type({"title": "Research Intern", "type": "Contract"})


def test_five_fields_and_near_matches():
    p = empty_profile()
    p["facts"] = {k: fact(v) for k, v in {"Years of work experience": "0", "Institution": "Example College",
                  "Branch": "AI & Data Science", "Degree": "B.Tech", "Portfolio URL": "https://example.test/me"}.items()}
    choices = ["0-3 Years", "4-6 Years", "7+ Years"]
    assert resolve("Overall years of Experience", "select", p, choices)[0] == choices[0]
    assert resolve("Overall years of React Experience", "select", p, choices)[0] is None
    assert resolve("Portfolio or personal website URL", "url", p)[0] == "https://example.test/me"
    assert resolve("Employer portfolio or personal website URL", "url", p)[0] is None
    for label, answer in [("School", "Example College"), ("Degree", "Bachelor's Degree"),
                          ("Discipline", "AI and Data Science")]:
        assert resolve(label, "combobox", p, [answer, "Other"])[0] == answer
        assert resolve(label, "select", p, [answer, answer.upper()])[0] is None
        assert resolve(label, "select", p, ["Other", answer + " Engineering"])[0] is None
    assert resolve("Degree", "select", p, ["Bachelor", "B.Tech"])[0] is None
    assert resolve("End date year", "number", p)[0] is None


def test_signature_and_scoped_year(tmp_path):
    profile, job = setup(tmp_path, "Lever")
    for label in ["Resume", "R\u00e9sum\u00e9/CV", "Attach R\u00e9sum\u00e9"]:
        assert resolve(label, "file", profile)[0] == "resume.pdf"
        assert "resume" in display_text(label)
    mock = MockBoard("Lever")
    mock.html = mock.html.replace("<button", """
        <div class="application-question">Sign this application by typing my name below</div>
        <div class="application-question"><label>Full Name<input name="confirm" required></label></div>
        <div class="education--form"><label>End date year<input type=number id="end-year--0"></label></div>
        <button""")
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    assert row["status"] == INPUT and not mock.posts
    assert row["fields"][0]["value"] == "Example Candidate"
    assert row["fields"][-2]["sensitive"] and not row["fields"][-2]["value"]
    assert row["fields"][-1]["value"] == "2027"
    with pytest.raises(ValueError, match="Review changed"):
        prepare(tmp_path, [job], job, open_page=mock.open, expected_version="different")


def test_preview_retry_does_not_overwrite_edits(tmp_path):
    from jobyukti.application_queue import review_previews
    from jobyukti.ui.tracker import key
    profile, job = setup(tmp_path, "Lever")
    board = MockBoard("Lever")
    board.html = board.html.replace("<button", """
        <label for="school">School</label><select id="school" class="select2-hidden-accessible"><option value="">Choose</option>
            <option>Sample College</option><option>Other</option></select><span class="select2">
            <span class="select2-selection" role="combobox">Choose</span></span><button""")
    profile["facts"]["Institution"] = fact("Sample College")
    (tmp_path/"profile.json").write_bytes(encode(profile))
    row = prepare(tmp_path, [job], job, open_page=board.open)
    assert row["fields"][-1]["value"] == "Sample College"
    profile["facts"]["Institution"] = fact("Other College")
    (tmp_path/"profile.json").write_bytes(encode(profile))
    def unavailable():
        raise OSError("offline")
    failed = prepare(tmp_path, [job], job, open_page=unavailable, expected_version=row["version"])
    assert failed["fields"] == row["fields"] and not failed["signature"]
    projected = review_previews({key(job): failed}, *read_profile(tmp_path))[key(job)]
    assert projected["refreshed"] and not projected["fields"][-1]["value"] and not board.posts
