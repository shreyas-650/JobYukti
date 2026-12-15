"""Adversarial review cases. Synthetic answers, offline forms and no sends."""
import base64
import json

import pytest
from streamlit.testing.v1 import AppTest

from jobyukti.application_forms import HostedForm, city_match, validate_letter
from jobyukti.application_queue import prepare, save_letter
from jobyukti.assisted import launch
from jobyukti.profile.model import encode
from jobyukti.ui import application_review, website
from jobyukti.ui.tracker import key, records
from jobyukti.website import Website
from tests.ui.test_application_automation import MockBoard, fact, setup


@pytest.mark.parametrize("name,raw", [
    ("empty.txt", b""), ("whitespace.txt", b"\r\n "), ("bad.exe", b"Test"),
    ("fake.pdf", b"Test"), ("renamed.docx", b"%PDF-abc"), ("wrong.txt", b"\0x"),
    ("renamed-resume.pdf", b"%PDF-fixture"),
])
def test_invalid_letter_does_not_replace_previous_review(tmp_path, name, raw):
    profile, job = setup(tmp_path, "Greenhouse")
    upload = dict(mode="file", name=name, content=base64.b64encode(raw).decode())
    with pytest.raises(ValueError):
        validate_letter(upload, ["txt", "pdf", "docx"], profile)


def test_picker_uses_one_city_in_confirmed_country_only():
    options = ["Sample City, North, India", "Sample City Road, India"]
    assert city_match("Sample City", "India", options) == options[0]
    assert city_match("Sample City", "India", options + ["Sample City, South, India"]) is None
    assert city_match("Sample City", None, options) is None
    assert city_match("Sample City", "Canada", options) is None
    assert city_match("Sample City", None, ["Sample City"]) == "Sample City"


def test_lever_picker_verify_hidden_choice_and_blur(tmp_path):
    profile, job = setup(tmp_path, "Lever")
    profile["facts"].update({"Country": fact("India"), "Form: Current location": fact("Sample City")})
    board = MockBoard("Lever")
    board.html = """<form id="application-form">
      <div class="application-question"><label class="application-label" for="city">Current location</label>
      <input id="city" name="location" class="location-input" required
          onblur="if(!chosen.value)this.value=''" onkeyup="pick.hidden=false">
      <input type="hidden" id="chosen" name="selectedLocation">
      <div id="pick" hidden class="dropdown-location" onmousedown="
        city.value=this.innerText;chosen.value=JSON.stringify({name:city.value});this.hidden=true">
        Sample City, North, India</div></div>
      <label>Email<input type="email"></label><button>Submit application</button></form>"""
    with board.open() as page:
        form = HostedForm(page, job)
        fields = form.prepare(profile)
        assert fields[0]["selected_city"] == "Sample City, North, India"
        assert form.verify_values() and not board.posts
        page.locator("#chosen").evaluate("el=>el.value=''")
        assert not form.verify_values()


def test_conflicting_attachment_roles_never_filled(tmp_path):
    profile, job = setup(tmp_path, "Greenhouse")
    board = MockBoard("Greenhouse")
    board.html = """<meta charset="utf-8"><form id="application_form"><label>Cover letter<input type=file id=resume></label>
      <label>Résumé<input type=file id=cover_letter></label><button>Submit application</button></form>"""
    with board.open() as page:
        fields = HostedForm(page, job).prepare(profile)
        assert all(f.get("manual") and not f["source"] for f in fields)
        assert page.locator("input").evaluate_all("xs=>xs.every(e=>!e.files.length)") and not board.posts


@pytest.mark.parametrize("second,expected", [("Other", True), ("Sample City, South, India", False)])
def test_greenhouse_city_picker_uses_own_menu(tmp_path, second, expected):
    profile, job = setup(tmp_path, "Greenhouse")
    profile["facts"].update({"Country":fact("India"), "Form: Current location":fact("Sample City")})
    board = MockBoard("Greenhouse")
    board.html = """<form id="application_form">
        <div class="select__value-container"><div class="single-value" id="cityname"></div>
        <input id="candidate-location" aria-label="Location (City)" role="combobox" aria-required="true"
            aria-controls="cities" aria-autocomplete="list" oninput="cities.hidden=!this.value">
        <div role="listbox" hidden id="cities">
        <div role="option" onclick="cityname.textContent=this.textContent;cities.hidden=true">Sample City, North, India</div>
        <div role="option">SECOND</div></div></div>
        <label>Email<input type=email></label><button>Submit application</button></form>""".replace("SECOND", second)
    with board.open() as page:
        form = HostedForm(page, job)
        fields = form.prepare(profile)
        assert bool(fields[0].get("selected_city")) == expected
        assert fields[1]["source"] and form.verify_values() == expected
        assert not board.posts


def test_review_survives_status_change_and_rejects_pending_edits(tmp_path, monkeypatch):
    profile, job = setup(tmp_path, "Greenhouse")
    board = MockBoard("Greenhouse")
    board.html = board.html.replace("<button", "<label>Cover letter<textarea></textarea></label>"
                                    "<label>Current company<input></label><button")
    row = prepare(tmp_path, [job], job, open_page=board.open)
    other = dict(job, employer="Another")
    path = tmp_path / "applications.json"
    path.write_text(json.dumps({key(other):dict(row,company="Another"),key(job):row}))
    monkeypatch.setattr(application_review,"saved_jobs",lambda _: [other,job])
    monkeypatch.setattr(website,"check_website",lambda j: Website("Supported","",job["url"]))
    app = AppTest.from_string("from pathlib import Path\nfrom jobyukti.ui.application_review import render_queue\n"
                              + f"render_queue(Path({str(tmp_path)!r}))",default_timeout=35).run()
    from functools import partial
    monkeypatch.setattr(application_review, "prepare", partial(prepare, open_page=board.open))
    app.selectbox[0].set_value(key(job)).run()
    assert not any(b.label == "Check website" for b in app.button)
    next(c for c in app.checkbox if c.label.startswith("I reviewed")).check().run()
    assert not next(b for b in app.button if b.label == "Submit now").disabled
    app.text_input[0].set_value("Test employer").run()
    assert not any(b.label in ("Submit now", "Fill application") for b in app.button)
    app.text_input[0].set_value("").run()
    assert next(b for b in app.button if b.label == "Submit now").disabled
    app.text_area[0].set_value("Draft A").run()
    assert not any(b.label in ("Submit now", "Fill application") for b in app.button)
    next(c for c in app.checkbox if c.label.startswith("I checked")).check().run()
    app.text_area[0].set_value("Draft B").run()
    assert next(b for b in app.button if b.label == "Save cover letter").disabled
    save_letter(tmp_path, [job], job, row["version"], dict(mode="text",content="Draft B"))
    app.run()
    assert app.selectbox[0].value == key(job) and not app.exception
    saved = records(tmp_path,[job])[key(job)]
    assert not saved["signature"] and saved["letter"]["content"] == "Draft B"
    assert not records(tmp_path,[other])[key(other)].get("letter") and not board.posts
    with pytest.raises(ValueError,match="Review your changes"):
        launch(tmp_path,[job],job,saved["version"])
    row = prepare(tmp_path,[job],job,open_page=board.open)
    profile["facts"]["Email"] = fact("changed@example.test")
    (tmp_path/"profile.json").write_bytes(encode(profile))
    with pytest.raises(ValueError,match="Review your changes"):
        launch(tmp_path,[job],job,row["version"])
