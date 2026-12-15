"""Use only locally fulfilled forms. No clicks on Submit or Approve."""
import pytest
from streamlit.testing.v1 import AppTest

from jobyukti.application_forms import HostedForm
from jobyukti.application_queue import INPUT, READY, approve, prepare, review_previews
from jobyukti.matching.form_answers import choice_fact
from jobyukti.profile.model import encode
from jobyukti.profile.store import read_profile
from jobyukti.storage import initialize_storage
from jobyukti.ui import application_review
from jobyukti.ui.tracker import key, records
from tests.ui.test_application_automation import MockBoard, fact, setup


GROUP = "Which work can you share?"
ITEMS = ["Articles", "Code", "None of the above"]
HTML = """<form id="application-form" method="post">
<label>Email<input type="email" required></label>
<fieldset aria-required="true"><legend>Which work can you share? *</legend>
<label>Articles<input type="checkbox" name="public[]" required value="a"></label>
<label>Code<input type="checkbox" name="public[]" required value="b"></label>
<label>None of the above<input type="checkbox" name="public[]" required value="c"></label></fieldset>
<fieldset><legend>Preferred schedule? *</legend>
<label>Early<input type="radio" name="hours" value="early"></label>
<label>Late<input type="radio" name="hours" value="late"></label></fieldset>
<label>Preferred editor<select required><option value="">Choose</option><option>Vim</option><option>Code</option></select></label>
<label>Attach<input type="file" id="cover_letter"></label>
<button>Submit application</button></form>"""


@pytest.mark.parametrize("platform", ["Greenhouse", "Lever"])
def test_choice_ui_to_actual_controls(tmp_path, monkeypatch, platform):
    directory = tmp_path / "active"
    initialize_storage(directory)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "private"))
    _, job = setup(directory, platform)
    mock = MockBoard(platform)
    mock.html = HTML
    initial = prepare(directory, [job], job, open_page=mock.open)
    assert initial["status"] == INPUT and len(initial["fields"]) == 5
    monkeypatch.setattr(application_review, "saved_jobs", lambda _: [job])
    from functools import partial
    from jobyukti.ui import website
    monkeypatch.setattr(website, "check_website", partial(website.check_website, open_page=mock.open))
    monkeypatch.setattr(application_review, "prepare", partial(prepare, open_page=mock.open))
    app = AppTest.from_string("from pathlib import Path\nfrom jobyukti.ui.application_review import render_queue\n"
        + "render_queue(Path(" + repr(str(directory)) + "))", default_timeout=30).run()
    assert not app.exception and not any(w.value for w in app.checkbox)
    assert len(app.checkbox) == 3 and app.radio[0].value is None and app.selectbox[-1].value is None
    app.checkbox[0].check().run()
    app.checkbox[2].check().run()
    assert [w.value for w in app.checkbox] == [False, False, True]
    app.checkbox[1].check().run()
    assert [w.value for w in app.checkbox] == [False, True, False]
    app.radio[0].set_value("Late").run()
    app.selectbox[-1].select("Vim").run()
    next(b for b in app.button if b.label == "Confirm and save answers").click().run()
    assert not app.exception and not app.error
    profile, revision = read_profile(directory)
    assert profile["facts"]["Choice: " + GROUP]["selected"] == ["Code"]
    assert profile["facts"]["Choice: " + GROUP]["options"] == ITEMS
    row = review_previews(records(directory, [job]), profile, revision)[key(job)]
    assert row["signature"] and row["signature"] != initial["signature"]
    assert [f["value"] for f in row["fields"]] == ["candidate@example.test", ["Code"], "Late", "Vim", None]
    assert row["status"] == READY and not mock.posts
    # A different set of choices must not inherit even an otherwise matching selection.
    mock.html = HTML.replace("Articles", "Books")
    changed = prepare(directory, [job], job, open_page=mock.open)
    assert changed["status"] == INPUT and changed["fields"][1]["value"] is None and not mock.posts


def test_group_verification_and_excluded_choices(tmp_path):
    profile, job = setup(tmp_path, "Greenhouse")
    profile["facts"]["Choice: " + GROUP] = choice_fact(ITEMS, ITEMS[:2], True)
    profile["facts"]["Choice: I accept the terms"] = choice_fact(["Yes"], ["Yes"], True)
    mock = MockBoard("Greenhouse")
    mock.html = HTML.split("<fieldset><legend>Preferred")[0] + """
        <fieldset><legend>I accept the terms</legend><label>Yes<input name="terms" type="checkbox"></label></fieldset>
        <button>Submit application</button></form>"""
    with mock.open() as page:
        form = HostedForm(page, job)
        fields = form.prepare(profile)
        assert fields[1]["value"] == ITEMS[:2] and fields[2]["manual"] and fields[2]["value"] is None
        assert not page.locator('[name=terms]').is_checked()
        assert form.verify_values()
        page.locator('[value=a]').uncheck()
        assert not form.verify_values()
    assert mock.posts == 0


def test_minimum_selections_and_native_multiple(tmp_path):
    profile, job = setup(tmp_path, "Lever")
    profile["facts"]["Choice: " + GROUP] = choice_fact(ITEMS, ITEMS[:1], True)
    profile["facts"]["Choice: Tools"] = choice_fact(["R", "C"], ["R", "C"], True)
    mock = MockBoard("Lever")
    mock.html = HTML.split("<fieldset><legend>Preferred")[0].replace(
        'aria-required="true"', 'aria-required="true" data-min-selections="2"') + """
        <label>Tools<select multiple><option>R</option><option>C</option></select></label>
        <button>Submit application</button></form>"""
    with mock.open() as page:
        form = HostedForm(page, job)
        fields = form.prepare(profile)
        assert fields[1]["value"] is None and fields[2]["value"] == ["R", "C"]
        assert not form.verify_values()
    assert mock.posts == 0


def test_live_style_range_readback(tmp_path):
    profile, job = setup(tmp_path, "Greenhouse")
    profile["facts"]["Form: React experience"] = fact("6 months")
    mock = MockBoard("Greenhouse")
    mock.html = """<form id="application-form" method="post">
      <div class="select__value-container"><span class="select__single-value"></span>
      <input role="combobox" aria-autocomplete="list" aria-controls="options" aria-label="Experience with React"
       onclick="document.querySelector('#options').hidden=false"
       onkeydown="if(event.key=='Escape')document.querySelector('#options').hidden=true"></div>
      <button>Submit application</button></form>
      <div id="options" role="listbox" hidden><div role="option">Under 6 months</div>
      <div role="option" onclick="document.querySelector('span').textContent=this.textContent;this.parentNode.hidden=true">6-12 months</div>
      <div role="option">1-2 years</div></div>"""
    with mock.open() as page:
        form = HostedForm(page, job)
        fields = form.prepare(profile)
        assert fields[0]["value"] == "6-12 months" and form.verify_values()
        page.locator("span").evaluate("s=>s.textContent='Under 6 months'")
        assert not form.verify_values()
    assert not mock.posts


def test_changed_choice_invalidates_approval_before_browser_opens(tmp_path):
    profile, job = setup(tmp_path, "Lever")
    mock = MockBoard("Lever")
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    assert row["status"] == READY
    profile["facts"]["Choice: Preferred language"] = choice_fact(["Rust", "Python"], ["Rust"], False)
    (tmp_path / "profile.json").write_bytes(encode(profile))
    result = approve(tmp_path, [job], job, row["version"], open_page=lambda: pytest.fail("Browser opened"))
    assert result["status"] == INPUT and not mock.posts


def test_optional_checkbox_group_stays_blank(tmp_path):
    _, job = setup(tmp_path, "Lever")
    mock = MockBoard("Lever")
    mock.html = """<form id="application-form"><label>Email<input type="email" required></label>
        <fieldset><legend>Extras</legend>
        <label>Articles<input type="checkbox" name="extra"></label>
        <label>Notes<input type="checkbox" name="extra"></label></fieldset>
        <button>Submit application</button></form>"""
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    assert len(row["fields"]) == 2 and row["fields"][1]["value"] is None
    assert row["status"] == READY and not mock.posts
