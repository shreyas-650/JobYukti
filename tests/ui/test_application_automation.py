"""The transport fulfills every browser request locally, including ATS-shaped URLs."""
import base64
import json
from contextlib import contextmanager
from datetime import date
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor

import pytest

from jobyukti.application_forms import browser_page, resolve, target
from jobyukti.matching.form_answers import choice_fact
from jobyukti.application_queue import (INPUT, READY, UNCLEAR, approve, auto_enabled, auto_fit,
                                        prepare, review_previews, set_auto, today, update, used_today)
from jobyukti.profile.model import empty_profile, encode
from jobyukti.ui.tracker import confirm_outcome, key, locked, records, save


def fact(value):
    return dict(value=value, source="User", confirmed_on=date.today().isoformat(), expires_on=None)


def setup(directory, platform):
    profile = empty_profile()
    profile["facts"] = {k:fact(v) for k,v in {
        "Full name": "Example Candidate", "Email": "candidate@example.test", "Phone": "+910000000000",
        "GitHub URL": "https://example.test/me", "Graduation year": "2027 (expected)"}.items()}
    profile["facts"]["Choice: Can you relocate?"] = choice_fact(["Yes", "No"], ["No"], False)
    profile["facts"]["Choice: Preferred language"] = choice_fact(["Rust", "Python"], ["Python"], False)
    profile["resume"] = dict(format="pdf", content=base64.b64encode(b"%PDF-fixture").decode())
    (directory / "profile.json").write_bytes(encode(profile))
    host = "https://jobs.lever.co/example/123" if platform == "Lever" else "https://job-boards.greenhouse.io/example/jobs/123"
    job = dict(employer="Example", title="Software Intern", url=host, status="Open",
               location="Remote - India", posting_id="123", source=platform, _key="example/123")
    (directory / "discovery").mkdir()
    (directory / "discovery/example.json").write_text(json.dumps({"jobs":{"123":job}}))
    return profile, job


class MockBoard:
    def __init__(self, platform):
        fid = "application-form" if platform == "Lever" else "application_form"
        self.html = f"""<form id="{fid}" method="POST">
        <label>Full name<input name="name" required></label><label>Email<input type="email" required></label>
        <label>Phone<input type="tel"></label><label>GitHub URL<input type="url"></label>
        <label>Resume/CV<input type="file" required></label>
        <fieldset><legend>Can you relocate?</legend><label>Yes<input type="radio" name="move" value="y"></label>
        <label>No<input type="radio" name="move" value="n"></label></fieldset>
        <label for="language">Preferred language</label><select id="language"><option>Rust</option><option>Python</option></select>
        <button type="submit">Submit application</button></form>"""
        self.result = "<h1>Application submitted!</h1>"
        self.posts = 0

    @contextmanager
    def open(self):
        with browser_page() as page:
            def serve(route):
                if route.request.method == "POST":
                    self.posts += 1
                    html = self.result
                else:
                    html = self.html
                route.fulfill(content_type="text/html", body=html)
            page.context.route("**/*", serve)
            yield page


@pytest.mark.parametrize("platform", ["Lever", "Greenhouse"])
def test_prepare_approve_receipt_no_duplicates(tmp_path, platform):
    _, job = setup(tmp_path, platform)
    mock = MockBoard(platform)
    profile_before = (tmp_path / "profile.json").read_bytes()
    listing_before = (tmp_path / "discovery/example.json").read_bytes()
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    assert row["status"] == READY and mock.posts == 0
    assert len(row["fields"]) == 7 and all(f["source"] for f in row["fields"])
    assert (tmp_path / row["screenshot"]).read_bytes().startswith(b"\x89PNG")
    applied = approve(tmp_path, [job], job, row["version"], open_page=mock.open)
    assert (applied["status"], applied["applied"], mock.posts) == ("Applied", today(), 1)
    assert (tmp_path / applied["proof"]).is_file()
    with pytest.raises(ValueError, match="already"):
        approve(tmp_path, [job], job, row["version"], open_page=mock.open)
    assert (tmp_path / "profile.json").read_bytes() == profile_before
    assert (tmp_path / "discovery/example.json").read_bytes() == listing_before


@pytest.mark.parametrize("html", [
    '<form id="application-form"><input name="Unknown"><button>Submit</button></form>',
    '<p>Sign in to apply</p>', '<div data-sitekey="mock">Verify you are human</div>',
    '<form id="application-form"><input role="combobox"><button>Submit</button></form>',
])
def test_missing_or_unsupported_never_submits(tmp_path, html):
    _, job = setup(tmp_path, "Lever")
    mock = MockBoard("Lever")
    mock.html = html
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    assert row["status"] == INPUT and (tmp_path / row["screenshot"]).exists()
    with pytest.raises(ValueError, match="Prepare"):
        approve(tmp_path, [job], job, row["version"], open_page=mock.open)
    assert mock.posts == 0


def test_success_text_without_a_send_does_not_lock(tmp_path):
    _, job = setup(tmp_path, "Greenhouse")
    mock = MockBoard("Greenhouse")
    mock.html = mock.html.replace('method="POST"', '''method="POST"
        onsubmit="event.preventDefault();document.body.innerHTML='<h1>Application submitted!</h1>'"''')
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    result = approve(tmp_path, [job], job, row["version"], open_page=mock.open)
    assert mock.posts == 0
    assert result["status"] == INPUT and not locked(result)
    assert used_today(records(tmp_path, [job])) == 0


def test_uncertain_receipt_prevents_any_retry(tmp_path):
    _, job = setup(tmp_path, "Lever")
    mock = MockBoard("Lever")
    mock.result = "<p>Processing</p>"
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    row = approve(tmp_path, [job], job, row["version"], open_page=mock.open)
    assert row["status"] == UNCLEAR and (tmp_path / row["proof"]).exists()
    with pytest.raises(ValueError, match="already"):
        prepare(tmp_path, [job], dict(job, location="Pune"), open_page=mock.open)
    assert mock.posts == 1
    confirm_outcome(tmp_path, [job], key(job), row["version"], False)
    reopened = prepare(tmp_path, [job], job, open_page=mock.open)
    assert reopened["status"] == READY and not locked(reopened)
    assert reopened["history"] == [row]
    assert (tmp_path / row["proof"]).exists()
    assert mock.posts == 1 and used_today(records(tmp_path, [job])) == 0


@pytest.mark.parametrize("prior", [
    {"status": UNCLEAR, "ever_applied": True, "applied": "2026-12-12"},
    {"status": UNCLEAR, "attempt_day": "2026-12-12"},
    {"status": "Skipped", "ever_applied": True, "attempt_day": "2026-12-12"},
])
@pytest.mark.parametrize("applied", [False, True])
def test_legacy_confirmation_is_versioned_and_scoped(tmp_path, prior, applied):
    _, job = setup(tmp_path, "Lever")
    uid = key(job)
    original = dict(prior, company=job["employer"], role=job["title"], url=job["url"],
                    version="old", notes="Keep these notes", cover="Keep my draft")
    other = dict(status=UNCLEAR, attempt_day="2026-12-12")
    (tmp_path / "applications.json").write_text(json.dumps({uid: original, "other": other}))
    assert locked(original)
    confirm_outcome(tmp_path, [job], uid, "old", applied)
    rows = records(tmp_path, [job])
    row = rows[uid]
    assert rows["other"] == other
    assert row["notes"] == original["notes"] and row["cover"] == original["cover"]
    assert locked(row) == applied
    if applied:
        assert row["status"] == "Applied manually" and row["applied"] == "2026-12-12"
    else:
        assert row["status"] == "Saved" and row["history"] == [original]
        assert not {"applied", "ever_applied", "attempt_day", "proof", "signature"}.intersection(row)
    with pytest.raises(ValueError, match="changed"):
        confirm_outcome(tmp_path, [job], uid, "old", not applied)


def test_changed_form_and_daily_limit(tmp_path):
    _, job = setup(tmp_path, "Greenhouse")
    mock = MockBoard("Greenhouse")
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    for i in range(10):
        save(tmp_path, [job], dict(job, title=str(i)), dict(status="Applied", applied=today()))
    assert used_today(records(tmp_path, [job])) == 10
    with pytest.raises(ValueError, match="Daily limit"):
        approve(tmp_path, [job], job, row["version"], open_page=mock.open)
    mock.html = mock.html.replace("Full name", "New question")
    row = approve(tmp_path, [job], job, row["version"], open_page=mock.open)
    assert mock.posts == 0 and row["status"] == INPUT


def test_opt_in_and_filters(tmp_path):
    profile, job = setup(tmp_path, "Lever")
    mock = MockBoard("Lever")
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    assert not auto_enabled(tmp_path)
    with pytest.raises(ValueError, match="off"):
        approve(tmp_path, [job], job, row["version"], automatic=True, open_page=mock.open)
    assert mock.posts == 0
    assert auto_fit(job, profile)
    for change in [dict(location="USA"), dict(title="Senior Developer"), dict(graduation_years=[2026]),
                   dict(description="You must graduate in 2025.")]:
        assert not auto_fit(dict(job, **change), profile)
    set_auto(tmp_path, True)
    with pytest.raises(ValueError, match="off"):
        approve(tmp_path, [job], job, row["version"], automatic=True, open_page=mock.open)
    assert mock.posts == 0 and not locked(records(tmp_path, [job])[key(job)])


def test_exact_confirmed_sources_and_url_validation(tmp_path):
    profile, job = setup(tmp_path, "Lever")
    profile["facts"]["Phone"]["confirmed_on"] = None
    profile["answers"]["Which city?"] = "Pune"
    assert resolve("Phone", "tel", profile)[0] is None
    assert resolve("Which city?", "text", profile)[0] is None
    assert resolve("Cover letter", "file", profile)[0] is None
    for url in ["https://jobs.lever.co.evil.example/example/123", "https://jobs.lever.co/different/123"]:
        with pytest.raises(ValueError):
            target(dict(job, url=url))


def test_preview_refresh_is_local_and_preserves_karya_and_receipts(tmp_path, monkeypatch):
    from jobyukti.profile.store import read_profile, save_profile
    from jobyukti.storage import initialize_storage
    from jobyukti.ui.tracker import confirm_outcome

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "private"))
    tmp_path = tmp_path / "active"
    initialize_storage(tmp_path)
    profile, job = setup(tmp_path, "Greenhouse")
    _, revision = read_profile(tmp_path)
    fields = [dict(label=label, kind="text", required=True, value=None, source="")
              for label in ("Last Name", "LinkedIn Profile", "Which city?")]
    draft = dict(status=INPUT, fields=fields, revision=revision, signature="old",
                 screenshot="old.png", version="original")
    rows = {"Enterpret": draft, "Other": dict(draft, status=READY),
            "Karya": dict(draft, status=UNCLEAR, attempt_day=today()),
            "Applied": dict(draft, status="Applied", proof="receipt.png"),
            "Manual": dict(draft, status="Applied manually", ever_applied=True)}
    journal = tmp_path / "applications.json"
    journal.write_text(json.dumps(rows))
    original = journal.read_bytes()
    proof = tmp_path / "receipt.png"
    proof.write_bytes(b"original")
    profile["facts"]["Last name"] = fact("Candidate")
    profile["facts"]["LinkedIn URL"] = fact("https://example.test/profile")
    profile["answers"]["Which city?"] = "Unconfirmed"
    save_profile(tmp_path, profile, revision)
    previews = review_previews(records(tmp_path, [job]), *read_profile(tmp_path))
    for name in ("Enterpret", "Other"):
        preview = previews[name]
        assert not preview["signature"] and not preview["screenshot"]
        assert [f["value"] for f in preview["fields"]] == ["Candidate", "https://example.test/profile", None]
        assert [f["state"] for f in preview["fields"]] == ["From profile", "From profile", "Missing answer"]
    for name in ("Karya", "Applied", "Manual"):
        assert previews[name] == rows[name]
    assert journal.read_bytes() == original and proof.read_bytes() == b"original"
    confirm_outcome(tmp_path, [job], "Karya", "original", False)
    reopened = review_previews(records(tmp_path, [job]), *read_profile(tmp_path))["Karya"]
    assert reopened["fields"][0]["value"] == "Candidate" and reopened["history"] == [rows["Karya"]]


def test_expired_answer_invalidates_preview_without_profile_edit(tmp_path):
    from jobyukti.profile.store import read_profile
    profile, job = setup(tmp_path, "Lever")
    profile["facts"]["Phone"].update(confirmed_on="2000-01-01", expires_on="2000-01-02")
    (tmp_path / "profile.json").write_bytes(encode(profile))
    _, revision = read_profile(tmp_path)
    row = dict(status=READY, revision=revision, fields=[dict(label="Phone", kind="tel", required=True,
               value="old", source="profile")], signature="old", screenshot="old.png")
    preview = review_previews({key(job): row}, profile, revision)[key(job)]
    assert preview["fields"][0]["value"] is None and preview["fields"][0]["state"] == "Missing answer"
    assert not preview["signature"] and not preview["screenshot"]
    assert row["signature"] == "old"


def test_preview_separates_failed_missing_and_optional(tmp_path):
    from jobyukti.profile.store import read_profile
    profile, job = setup(tmp_path, "Greenhouse")
    mock = MockBoard("Greenhouse")
    mock.html = """<form id="application-form" method="POST">
        <label>Email<input type="email" required oninput="this.value=''"></label>
        <label>Why us?<input required></label>
        <label>Preferred First Name<input></label>
        <label>Phone<input type="tel"></label>
        <button>Submit application</button></form>"""
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    rows = {key(job): row}
    fields = review_previews(rows, *read_profile(tmp_path))[key(job)]["fields"]
    assert [f["state"] for f in fields] == ["Autofill failed", "Missing answer", "Optional question", "Filled"]
    assert review_previews(rows, profile, "other")[key(job)]["fields"][0]["state"] == "Autofill failed"
    profile["facts"]["Email"] = fact("changed@example.test")
    assert review_previews(rows, profile, "changed")[key(job)]["fields"][0]["state"] == "From profile"
    assert mock.posts == 0


@pytest.mark.parametrize("platform", ["Lever", "Greenhouse"])
def test_optional_fields_allow_review_and_do_not_send(tmp_path, platform, monkeypatch):
    from functools import partial
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    from jobyukti.ui import application_review, website
    profile, job = setup(tmp_path, platform)
    profile["facts"]["Portfolio URL"] = fact("https://example.test/work")
    profile["facts"]["Form: Preferred First Name"] = fact("Ex")
    (tmp_path / "profile.json").write_bytes(encode(profile))
    mock = MockBoard(platform)
    label = "Personal website URL" if platform == "Lever" else "Website"
    mock.html = f"""<form id="application-form" method="post">
        <label>Email<input type="email" required></label>
        <label>Preferred given name<input></label>
        <label>{label}<input type="url"></label>
        <label>Attach<input id="cover_letter" type="file"></label>
        <button>Submit application</button></form>"""
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    assert row["status"] == READY and row["signature"]
    assert [f["value"] for f in row["fields"]] == [
        "candidate@example.test", "Ex", "https://example.test/work", None]
    assert row["fields"][-1]["label"] == "Cover letter"
    monkeypatch.setattr(application_review, "saved_jobs", lambda _: [job])
    monkeypatch.setattr(website, "check_website", partial(website.check_website, open_page=mock.open))
    source = "from pathlib import Path\nfrom jobyukti.ui.application_review import render_queue\nrender_queue(Path(" + repr(str(tmp_path)) + "))"
    app = AppTest.from_string(source, default_timeout=30).run()
    assert not app.exception and not app.error
    assert any(e.label.startswith("Optional questions (1)") for e in app.expander)
    assert not any(b.label == "Check website" for b in app.button)
    assert not app.exception and not app.error
    assert next(b for b in app.button if b.label == "Submit now").disabled
    next(c for c in app.checkbox if c.label.startswith("I reviewed")).check().run()
    assert not next(b for b in app.button if b.label == "Submit now").disabled
    assert mock.posts == 0 and not auto_enabled(tmp_path)


def test_blank_checks_reject_unverified_values_and_preserve_required_groups(tmp_path):
    from jobyukti.application_forms import HostedForm
    profile, job = setup(tmp_path, "Greenhouse")
    profile["facts"]["Portfolio URL"] = fact("https://example.test/work")
    mock = MockBoard("Greenhouse")
    mock.html = """<form id="application-form" method="post">
        <label>Email<input required></label>
        <label>Website<input name="company_website"></label>
        <label>Contact me<input type="checkbox"></label>
        <label>Other<select><option>One</option><option>Two</option></select></label>
        <fieldset><legend>Another question?</legend><label>A<input type="radio" name="other"></label>
        <label>B<input type="radio" name="other"></label></fieldset>
        <button>Submit application</button></form>"""
    with mock.open() as page:
        form = HostedForm(page, job)
        fields = form.prepare(profile)
        assert all(f["value"] is None for f in fields[1:])
        assert form.verify_values()
        page.get_by_role("checkbox").check()
        assert not form.verify_values()
        page.get_by_role("checkbox").uncheck()
        page.locator('[name="company_website"]').fill("unverified")
        assert not form.verify_values()
    mock.html = mock.html.replace('name="other"></label></fieldset>', 'name="other" required></label></fieldset>')
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    assert row["fields"][-1]["required"] and row["status"] == INPUT
    assert mock.posts == 0


def test_optional_autofill_failure_is_not_a_blank_optional_field(tmp_path):
    _, job = setup(tmp_path, "Lever")
    mock = MockBoard("Lever")
    mock.html = """<form id="application-form" method="post">
      <label>Email<input required></label>
      <label>Phone<input type="tel" oninput="this.value=''"></label>
      <button>Submit application</button></form>"""
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    assert row["fields"][1]["failed_answer"] and row["status"] == INPUT and mock.posts == 0


def test_concurrent_review_changes_have_one_winner(tmp_path):
    _, job = setup(tmp_path, "Lever")
    gate = Barrier(2)
    def edit(_):
        gate.wait()
        try:
            return update(tmp_path, [job], job, None, {"status":READY})["version"]
        except ValueError:
            return None
    with ThreadPoolExecutor(2) as pool:
        assert sum(bool(r) for r in pool.map(edit, range(2))) == 1
    assert key(job) in records(tmp_path, [job])


def test_two_concurrent_approvals_one_post(tmp_path, monkeypatch):
    from jobyukti.application_forms import HostedForm
    _, job = setup(tmp_path, "Lever")
    mock = MockBoard("Lever")
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    barrier = Barrier(2, timeout=40)
    verify = HostedForm.verify_values
    def together(form):
        result = verify(form)
        barrier.wait()
        return result
    monkeypatch.setattr(HostedForm, "verify_values", together)
    def click(_):
        try:
            return approve(tmp_path, [job], job, row["version"], open_page=mock.open)["status"]
        except ValueError:
            return "Duplicate"
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(click, range(2)))
    assert sorted(results) == ["Applied", "Duplicate"]
    assert mock.posts == 1


def test_review_screen_approval_and_summary(tmp_path, monkeypatch):
    from functools import partial
    from streamlit.testing.v1 import AppTest
    from jobyukti.ui import application_review
    _, job = setup(tmp_path, "Greenhouse")
    mock = MockBoard("Greenhouse")
    prepare(tmp_path, [job], job, open_page=mock.open)
    monkeypatch.setattr(application_review, "saved_jobs", lambda _: [job])
    monkeypatch.setattr(application_review, "approve", partial(approve, open_page=mock.open))
    from jobyukti.ui import website
    monkeypatch.setattr(website, "check_website", partial(website.check_website, open_page=mock.open))
    source = "from pathlib import Path\nfrom jobyukti.ui.application_review import render_queue\nrender_queue(Path(" + repr(str(tmp_path)) + "))"
    app = AppTest.from_string(source, default_timeout=60).run()
    assert not app.exception and not app.toggle and not auto_enabled(tmp_path)
    assert len(app.table[0].value) == 7 and mock.posts == 0
    assert not any(b.label == "Check website" for b in app.button)
    assert not app.exception and mock.posts == 0
    assert next(b for b in app.button if b.label == "Submit now").disabled
    next(c for c in app.checkbox if c.label.startswith("I reviewed")).check().run()
    assert not mock.posts
    next(b for b in app.button if b.label == "Submit now").click().run()
    assert not app.exception and mock.posts == 1
    assert not app.exception
    assert records(tmp_path, [job])[key(job)]["status"] == "Applied"


def test_greenhouse_accessible_combobox(tmp_path):
    profile, job = setup(tmp_path, "Greenhouse")
    profile["facts"]["Choice: Preferred language"] = choice_fact(["Python"], ["Python"], False)
    (tmp_path / "profile.json").write_bytes(encode(profile))
    mock = MockBoard("Greenhouse")
    mock.html = """<form id="application-form" method="post">
      <div class="select__value-container"><span class="select__single-value"></span>
      <input role="combobox" aria-autocomplete="list" aria-controls="options" aria-label="Preferred language"
       onclick="document.querySelector('#options').hidden=false"
       oninput="document.querySelector('#options').hidden=false"></div>
      <button type="submit">Submit application</button></form>
      <div id="options" role="listbox" hidden><div role="option"
       onclick="document.querySelector('span').textContent='Python';this.parentNode.hidden=true">Python</div></div>"""
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    assert row["status"] == READY and mock.posts == 0
    assert approve(tmp_path, [job], job, row["version"], open_page=mock.open)["status"] == "Applied"


def test_automatic_queue_routes_jobs_and_honors_switch(tmp_path, monkeypatch):
    from functools import partial
    from jobyukti import application_queue as queue
    _, job = setup(tmp_path, "Lever")
    mock = MockBoard("Lever")
    monkeypatch.setattr(queue, "prepare", partial(prepare, open_page=mock.open))
    monkeypatch.setattr(queue, "approve", partial(approve, open_page=mock.open))
    outside = dict(job, title="Senior Developer", location="London", _key="example/456")
    jobs = [outside, job]
    queue.auto_next(tmp_path, jobs)
    assert records(tmp_path, jobs) == {}
    set_auto(tmp_path, True)
    queue.auto_next(tmp_path, jobs)
    queue.auto_next(tmp_path, jobs)
    rows = records(tmp_path, jobs)
    assert rows[key(job)]["status"] == READY and rows[key(job)]["signature"] and not mock.posts
    assert rows[key(outside)]["status"] == READY and not rows[key(outside)]["signature"]
    queue.auto_next(tmp_path, jobs)
    assert not mock.posts and not locked(records(tmp_path, jobs)[key(job)])
def test_visible_challenge_only():
    from jobyukti.application_forms import browser_page, challenge
    with browser_page() as page:
        for html, blocked in [
            ("<script src='about:blank'></script><div data-sitekey='mock' style='height:0'></div>", False),
            ("<iframe title='hCaptcha' style='visibility:hidden'></iframe>", False),
            ("<div class='grecaptcha-badge'><iframe title='reCAPTCHA'></iframe></div>", False),
            ("<iframe title='hCaptcha challenge'></iframe>", True),
            ("<span hidden>Sign in to apply</span>", False),
            ("<label>Password<input type='password'></label>", True),
        ]:
            page.set_content(html)
            assert challenge(page) == blocked

@pytest.mark.parametrize("outcome", ["receipt", "closed", "uncertain"])
def test_assisted_window_waits_for_user(tmp_path, monkeypatch, outcome):
    from threading import Event
    from jobyukti import assisted
    _, job = setup(tmp_path, "Lever")
    mock = MockBoard("Lever")
    if outcome == "uncertain":
        mock.result = "<p>Processing</p>"
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    done = Event()
    @contextmanager
    def visible_window(*, visible):
        assert visible
        try:
            with mock.open() as page:
                wait = page.wait_for_timeout
                def user_action(ms):
                    if mock.posts:
                        page.close()
                        return
                    assert mock.posts == 0
                    assert records(tmp_path, [job])[key(job)] == row
                    assert page.get_by_label("Full name").input_value() == "Example Candidate"
                    if outcome != "closed":
                        page.get_by_role("button", name="Submit application").click()
                        wait(ms)
                    else:
                        page.close()
                page.wait_for_timeout = user_action
                yield page
        finally:
            done.set()
    monkeypatch.setattr(assisted, "browser_page", visible_window)
    assisted.launch(tmp_path, [job], job, row["version"])
    assert done.wait(40)
    final = records(tmp_path, [job])[key(job)]
    assert mock.posts == int(outcome != "closed")
    if outcome == "receipt":
        assert final["status"] == "Applied manually" and (tmp_path / final["proof"]).exists()
    elif outcome == "uncertain":
        assert final["status"] == UNCLEAR
        assert used_today({key(job): final}) == 1
    else:
        assert final == row
        assert used_today({key(job): final}) == 0
        assert prepare(tmp_path, [job], job, open_page=mock.open)["status"] == READY

def test_resume_control_and_hidden_listbox(tmp_path):
    _, job = setup(tmp_path, "Greenhouse")
    mock = MockBoard("Greenhouse")
    mock.html = """<form id="application-form" method="post">
      <ul role="listbox" hidden></ul>
      <div class="file-upload" aria-required="true">
      <label>Attach<input id="resume" type="file"></label></div>
      <label>Attach<input id="cover_letter" type="file"></label>
      <button>Submit application</button></form>"""
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    resume, cover = row["fields"]
    assert resume["value"] == "resume.pdf" and not cover["source"]
    assert mock.posts == 0


def test_saved_contact_confirmation_to_greenhouse(tmp_path, monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    from jobyukti import storage
    from jobyukti.profile.store import read_profile
    from jobyukti.profile.model import confirmed_facts

    profile, job = setup(tmp_path, "Greenhouse")
    # Isolate the profile editor from the minimal mock discovery snapshot.
    editor = tmp_path / "editor"
    editor.mkdir()
    monkeypatch.setattr(storage, "DATA_DIR", editor)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "private"))
    profile["facts"]["First name"] = fact("Example")
    profile["facts"]["Last name"] = fact("Candidate")
    for name in ["Last name", "Email", "Phone"]:
        profile["facts"][name]["confirmed_on"] = None
    (editor / "profile.json").write_bytes(encode(profile))
    assert resolve("Last Name", "text", profile)[0] is None
    app = AppTest.from_file(str(Path(__file__).parents[2] / "jobyukti/ui/app.py"), default_timeout=30).run()
    next(b for b in app.sidebar.button if b.label == "Profile").click().run()
    next(w for w in app.text_input if w.label == "Country").set_value("India")
    next(w for w in app.button if w.label == "Save details").click().run()
    assert not app.exception and not app.error
    saved = read_profile(editor)[0]
    assert saved["facts"]["First name"] == profile["facts"]["First name"]
    assert confirmed_facts(saved)["Country"] == "India"
    (tmp_path / "profile.json").write_bytes(encode(saved))
    board = MockBoard("Greenhouse")
    board.html = """<form id="application-form" method="post">
        <label>First Name<input></label><label>Last Name<input></label>
        <label>Email<input type="email"></label><label>Phone<input type="tel"></label>
        <div class="select__value-container"><span class="select__single-value"></span>
        <input role="combobox" aria-autocomplete="list" aria-controls="options" aria-label="Country"
          oninput="document.querySelector('#options').hidden=false">
        <input aria-hidden="true" tabindex="-1" class="test-requiredInput" required></div>
        <button>Submit application</button></form>
        <div id="options" role="listbox" hidden><div role="option"
          onclick="document.querySelector('span').textContent='India +91';this.parentNode.hidden=true">India +91</div></div>"""
    row = prepare(tmp_path, [job], job, open_page=board.open)
    assert [f["value"] for f in row["fields"]] == ["Example","Candidate","candidate@example.test","+910000000000","India"]
    assert board.posts == 0


def test_greenhouse_signed_attachment_and_final_readback(tmp_path):
    _, job = setup(tmp_path, "Greenhouse")
    mock = MockBoard("Greenhouse")
    mock.html = """<form class="application--form" method="post">
      <label>Email<input id="email" type="email"></label>
      <div class="file-upload" aria-required="true"><input type="file" id="resume"></div>
      <button>Submit application</button></form>
      <script>
        setTimeout(() => document.querySelector('#email').value = '', 200);
        document.querySelector('#resume').onchange = async function() {
          const data = new FormData();
          data.append('policy','mock');
          data.append('x-amz-signature','mock');
          data.append('file',this.files[0]);
          const response = await fetch('https://grnhse-prod-jben-us-west-2.s3.us-west-2.amazonaws.com/',
            {method:'POST',body:data});
          if (response.ok) this.parentElement.textContent='resume.pdf';
        };
      </script>"""
    @contextmanager
    def intercepted():
        with mock.open() as page:
            page.context.route("https://grnhse-prod-jben-us-west-2.s3.us-west-2.amazonaws.com/",
                               lambda route: route.fulfill(status=204, headers={"Access-Control-Allow-Origin":"*"}))
            yield page
    row = prepare(tmp_path, [job], job, open_page=intercepted)
    assert row["status"] == READY and not mock.posts
    email, resume = row["fields"]
    assert email["source"] and resume["uploaded"] and resume["required"]
