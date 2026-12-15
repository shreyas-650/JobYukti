"""Local forms only. No application request leaves the test browser."""
import base64
import json

import pytest

from jobyukti.application_forms import HostedForm, resolve, target
from jobyukti.application_queue import INPUT, READY, prepare, review_previews, save_letter, scoped_letter
from jobyukti.profile.model import encode
from jobyukti.profile.store import read_profile
from jobyukti.ui.tracker import key, records
from jobyukti.website import check_website, feed_embed
from tests.ui.test_application_automation import MockBoard, fact, setup
from tests.ui.test_guided_apply import click, jobs_screen
from tests.ui.test_website import COMPANY, pages


GH_LETTER = """<div class="file-upload" aria-required="false">
<label>Attach<input type="file" id="cover_letter" accept=".txt,.pdf"></label>
<button type="button" data-testid="cover_letter-text"
 onclick="this.insertAdjacentHTML('afterend','<textarea id=cover_letter_text></textarea>')">
 Enter manually</button></div>"""
LETTER = dict(mode="text", content="First line.\nSecond line.")
LINK = "Do you have portfolio or Github? if yes please attach the link below"
START = "If you join our company, what is your available start date?"
YEAR = "Which year will you be graduating ?"


def test_script_only_board_requires_feed_identity_and_real_form(tmp_path):
    _, job = setup(tmp_path, "Greenhouse")
    job["url"] = COMPANY + "?gh_jid=123"
    (tmp_path / "discovery/example.json").write_text(json.dumps({"jobs": {"123": job}}))
    embedded = "https://job-boards.greenhouse.io/embed/job_app?for=example&token=123"
    mock = pages({job["url"]: "<button>Start application</button>", embedded: MockBoard("Greenhouse").html})
    assert check_website(job, open_page=mock).url == embedded
    row = prepare(tmp_path, [job], job, open_page=mock, form_url=embedded)
    assert row["status"] == READY and row["url"] == job["url"]
    for modified in [dict(job, source="Manual"), dict(job, _key="example/321"),
                     dict(job, url=COMPANY + "?gh_jid=999"), dict(job, url=job["url"] + "&gh_jid=456")]:
        assert not feed_embed(modified)
    with mock() as page:
        form = HostedForm(page, job, form_url=embedded)
        assert form.post_target("https://job-boards-api.greenhouse.io/v1/boards/example/jobs/123")
        assert not form.post_target("https://job-boards-api.greenhouse.io/v1/boards/example/jobs/999")
        for bad in [embedded.replace("example", "wrong"), embedded + "&token=123", embedded + "4"]:
            assert not form.destination(bad)
            with pytest.raises(ValueError):
                target(job, bad)
    assert not check_website(job, open_page=pages({job["url"]: "Apply", embedded: 503})).url


def test_cover_editor_review_and_remove(tmp_path, monkeypatch):
    app, folder, board, job = jobs_screen(tmp_path, monkeypatch, "Greenhouse")
    before = (folder / "profile.json").read_bytes()
    board.html = board.html.replace("<button", GH_LETTER + "<button")
    click(app, "Apply")
    def row():
        return records(folder, [job])[key(job)]
    assert row()["status"] == READY and row()["fields"][-1]["letter_types"] == ["pdf", "txt"]
    radio = next(r for r in app.radio if r.label.startswith("How would"))
    radio.set_value("text").run()
    next(t for t in app.text_area if t.label.startswith("Write your")).set_value(LETTER["content"]).run()
    assert next(b for b in app.button if b.label == "Save cover letter").disabled
    next(c for c in app.checkbox if c.label.startswith("I checked")).check().run()
    click(app, "Save cover letter")
    assert row()["letter"] == LETTER and row()["signature"]
    assert not scoped_letter(row(), dict(job, _key="example/456"))
    assert not scoped_letter(row(), dict(job, url=job["url"] + "?other"))
    assert not any(b.label == "Update application" for b in app.button)
    assert row()["status"] == READY and row()["fields"][-1]["value"] == LETTER["content"]
    assert len(row()["fields"]) == 8
    assert any("verified on the preview" in s.value for s in app.success)
    click(app, "Remove cover letter")
    assert not any(b.label == "Update application" for b in app.button)
    assert row()["status"] == READY and not row()["fields"][-1]["source"]
    assert (folder / "profile.json").read_bytes() == before and not board.posts


@pytest.mark.parametrize("platform", ["Lever", "Greenhouse"])
def test_letter_file_and_text_are_checked_separately(tmp_path, platform):
    profile, job = setup(tmp_path, platform)
    board = MockBoard(platform)
    board.html = board.html.replace("<button", '<label>Cover letter<input type=file accept=".pdf"></label><button')
    row = prepare(tmp_path, [job], job, open_page=board.open)
    assert row["status"] == READY
    with pytest.raises(ValueError):
        save_letter(tmp_path, [job], job, row["version"], LETTER)
    file = dict(mode="file", name="letter.pdf", content=base64.b64encode(b"%PDF-test-letter").decode())
    save_letter(tmp_path, [job], job, row["version"], file)
    result = prepare(tmp_path, [job], job, open_page=board.open)
    assert result["status"] == READY and result["fields"][-1]["value"] == "letter.pdf"
    with board.open() as page:
        form = HostedForm(page, job)
        form.prepare(profile, assisted=True, letter=file)
        assert form.verify_values()
        page.locator("input[type=file]").last.set_input_files([])
        assert not form.verify_values()
    board.html = board.html.replace('<input type=file accept=".pdf">', "<textarea></textarea>")
    assert prepare(tmp_path, [job], job, open_page=board.open)["status"] == INPUT
    with board.open() as page:
        form = HostedForm(page, job)
        form.prepare(profile, letter=LETTER)
        assert form.verify_values()
        page.locator("textarea").fill("Changed")
        assert not form.verify_values()
    assert not board.posts


def test_optional_fields_and_sensitive_choices(tmp_path, monkeypatch):
    app, folder, board, job = jobs_screen(tmp_path, monkeypatch, "Lever")
    profile = read_profile(folder)[0]
    profile["facts"].update({"Availability": fact("Immediately"), "Portfolio URL": fact("https://example.test/site")})
    (folder / "profile.json").write_bytes(encode(profile))
    board.html = board.html.replace("<button", f"""<label>Current company<input></label>
        <label>{YEAR}<input></label><label>{LINK}<input></label><h3>Start Date</h3>
        <label>{START}<input></label>
        <label>Editor<select><option value="">Choose</option><option>Vim</option><option>Code</option></select></label>
        <label>I consent to future contact<input type=checkbox name=consent></label><button""")
    click(app, "Apply")
    row = records(folder, [job])[key(job)]
    assert [f["value"] for f in row["fields"][-6:]] == [None,"2027","https://example.test/site","Immediately",None,None]
    assert any("No matching confirmed answer" in s.value for s in app.caption)
    assert any("consent question" in s.value for s in app.caption)
    assert not any("consent" in c.label for c in app.checkbox)
    row["fields"][-3].update(manual=True, source="", value=None)
    old = review_previews({"old": row}, *read_profile(folder))["old"]
    assert old["refreshed"] and old["fields"][-3]["value"] == "Immediately"
    next(t for t in app.text_input if t.label == "Current company").set_value("Example Studio")
    next(t for t in app.selectbox if t.label == "Editor").set_value("Vim")
    click(app, "Save optional answers")
    assert not any(b.label == "Update application" for b in app.button)
    fields = records(folder, [job])[key(job)]["fields"]
    assert fields[-6]["value"] == "Example Studio" and fields[-2]["value"] == "Vim"
    assert not fields[-1]["source"] and not board.posts


def test_no_guessing_on_qualified_questions(tmp_path):
    profile, _ = setup(tmp_path, "Lever")
    profile["facts"]["Availability"] = fact("Immediately")
    assert resolve(LINK, "text", profile)[0] == "https://example.test/me"
    for label in ["Do you have portfolio or GitHub?", "Your company portfolio or Github",
                  "Which year will you be graduating from high school?", "If you join our company in May, what is your available start date?",
                  "If you join us, what is your available start date in London?"]:
        assert resolve(label, "text", profile)[0] is None
    assert resolve(START, "date", profile)[0] is None


def test_lever_resume_parser_is_not_an_attachment_receipt(tmp_path):
    profile, job = setup(tmp_path, "Lever")
    board = MockBoard("Lever")
    board.html += """<script>document.querySelector('input[type=file]').onchange = () =>
        fetch('/parseResume', {method:'POST',body:'offline test'}).catch(()=>{});</script>"""
    with board.open() as page:
        form = HostedForm(page, job)
        fields = form.prepare(profile)
        assert fields[4]["parser_skipped"] and form.verify_values() and not board.posts
        page.locator("input[type=file]").set_input_files([])
        assert not form.verify_values()
    board.html = board.html.replace("/parseResume", "/unrecognized-upload")
    row = prepare(tmp_path, [job], job, open_page=board.open)
    assert row["status"] == INPUT and "separate transfer" in row["reason"] and not board.posts


def test_two_greenhouse_uploads_require_separate_proof(tmp_path):
    profile, job = setup(tmp_path, "Greenhouse")
    board = MockBoard("Greenhouse")
    board.html = """<form class="application--form">
        <div class="file-upload"><input type="file" id="resume"></div>
        <div class="file-upload"><input type="file" id="cover_letter" accept=".pdf"></div>
        <button>Submit application</button></form>
        <script>for (const input of document.querySelectorAll('input')) {
          input.onchange = async () => {
            const data = new FormData();
            data.append('x-amz-signature','test');
            data.append('policy','test');
            data.append('file',input.files[0]);
            const result = await fetch('https://grnhse-prod-jben-us-west-2.s3.us-west-2.amazonaws.com/',
              {method:'POST',body:data});
            if (result.ok) input.parentElement.textContent=input.files[0].name;
          }
        }</script>"""
    # Same filenames must not let one displayed attachment stand in for both.
    letter = dict(mode="file", name="resume.pdf", content=base64.b64encode(b"%PDF-different").decode())
    uploads = []
    def receive(route):
        uploads.append(route.request.post_data_buffer)
        route.fulfill(status=204, headers={"Access-Control-Allow-Origin": "*"})
    with board.open() as page:
        page.context.route("https://grnhse-prod-jben-us-west-2.s3.us-west-2.amazonaws.com/", receive)
        form = HostedForm(page, job)
        fields = form.prepare(profile, letter=letter)
        assert len(uploads) == 2 and b"%PDF-fixture" in uploads[0] and b"%PDF-different" in uploads[1]
        assert all(f["uploaded"] for f in fields) and form.verify_values()
        page.locator(".file-upload").last.evaluate("el=>el.textContent=''")
        assert not form.verify_values() and not board.posts
