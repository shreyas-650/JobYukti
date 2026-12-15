"""Offline phase 6 checks. No test clicks Submit or uses an employer network."""
from contextlib import contextmanager
from types import SimpleNamespace
import json

import pytest
from streamlit.testing.v1 import AppTest

from jobyukti import assisted, assistance_state as sessions
from jobyukti.application_forms import resolve
from jobyukti.application_queue import INPUT, prepare, update, reserve_attempt
from jobyukti.profile.model import confirmed_facts, empty_profile, encode
from jobyukti.ui.tracker import key, records, locked, update_records
from tests.ui.test_application_automation import MockBoard, setup, fact


@pytest.mark.parametrize("question", [
    "Password", "oneTimeCode", "OTP", "Verification code", "Security PIN", "Enter your 6 digit code",
    "Coding assessment", "Skills test", "Write a function", "Technical challenge", "Quiz",
])
def test_private_fields_cannot_be_saved_or_reused(question):
    profile = empty_profile()
    profile["answers"][question] = "synthetic"
    profile["facts"]["Form: " + question] = fact("synthetic")
    assert resolve(question, "text", profile) == (None, "")
    assert not confirmed_facts(profile)
    with pytest.raises(ValueError, match="company website"):
        encode(profile)


BODY = """<form id="application-form" method="POST">
<label>Full name<input name="name" required></label>
<button type="submit">Submit application</button></form>"""


def run_window(tmp_path, monkeypatch, board, job, row, steps):
    """Drive pauses on the Playwright owning thread and surface test failures outside it."""
    failures = []
    uid = key(job)
    steps = iter(steps)
    @contextmanager
    def visible_window(*, visible):
        assert visible
        with board.open() as page:
            wait = page.wait_for_timeout
            def interact(ms):
                if ms != 500:
                    return wait(ms)
                try:
                    expected, action = next(steps)
                    assert sessions.status(tmp_path, uid) == expected
                    if callable(action):
                        action(page)
                    elif action == "close":
                        page.close()
                    else:
                        sessions.command(tmp_path, uid, action)
                except BaseException as exc:
                    failures.append(exc)
                    page.close()
            page.wait_for_timeout = interact
            yield page
    monkeypatch.setattr(assisted, "browser_page", visible_window)
    monkeypatch.setattr(assisted, "Thread", lambda target, daemon: SimpleNamespace(start=target))
    assisted.launch(tmp_path, [job], job, row["version"])
    if failures:
        raise failures[0]
    assert not list(steps)
    assert board.posts == 0
    assert not locked(records(tmp_path, [job])[uid])


@pytest.mark.parametrize("state,wall", [
    ("captcha", "<p>Verify you are human</p>"),
    ("login", "<label>Sign in<input type=password></label>"),
    ("code", "<label>Enter the code<input autocomplete=one-time-code></label>"),
    ("assessment", "<h2>Technical assessment</h2><textarea></textarea>"),
])
def test_private_pause_then_continue(tmp_path, monkeypatch, state, wall):
    _, job = setup(tmp_path, "Lever")
    board = MockBoard("Lever")
    board.html = wall
    row = prepare(tmp_path, [job], job, open_page=board.open)
    assert row["status"] == INPUT and not row["fields"]
    def complete(page):
        # A local fixture replaces its own prompt with a blank form.
        page.set_content(BODY)
        sessions.command(tmp_path, key(job), "continue")
    def check(page):
        assert page.get_by_label("Full name").input_value() == "Example Candidate"
        page.close()
    run_window(tmp_path, monkeypatch, board, job, row, [(state, "continue"), (state, complete), ("ready", check)])
    assert sessions.status(tmp_path, key(job)) == "closed"


@pytest.mark.parametrize("state,label", [("private", "Gender"), ("missing", "Favorite editor")])
def test_recheck_preserves_user_input_and_cancel(tmp_path, monkeypatch, state, label):
    _, job = setup(tmp_path, "Lever")
    board = MockBoard("Lever")
    board.html = BODY.replace("<button", f'<label>{label}<input name="extra" required></label><button')
    row = prepare(tmp_path, [job], job, open_page=board.open)
    def type_answers(page):
        page.get_by_label("Full name").fill("An edit")
        page.get_by_label(label).fill("Local answer")
        sessions.command(tmp_path, key(job), "continue")
    def pause(page):
        assert page.get_by_label("Full name").input_value() == "An edit"
        assert page.get_by_label(label).input_value() == "Local answer"
        sessions.pause_all(tmp_path)
        sessions.command(tmp_path, key(job), "continue")
    def allow(page):
        sessions.pause_all(tmp_path, False)
        assert sessions.status(tmp_path, key(job)) == "paused"
        sessions.command(tmp_path, key(job), "continue")
    run_window(tmp_path, monkeypatch, board, job, row, [(state, "continue"), (state, type_answers),
               ("ready", pause), ("paused", allow), ("ready", "cancel")])
    assert sessions.status(tmp_path, key(job)) == "cancelled"
    assert records(tmp_path, [job])[key(job)] == row
    assert all(b"Local answer" not in f.read_bytes() for f in tmp_path.glob("*.json"))


@pytest.mark.parametrize("cause", ["expired", "closed", "restarted"])
def test_reopen_uses_confirmed_details_only(tmp_path, monkeypatch, cause):
    _, job = setup(tmp_path, "Lever")
    uid = key(job)
    board = MockBoard("Lever")
    board.html = BODY
    row = prepare(tmp_path, [job], job, open_page=board.open)
    if cause == "restarted":
        sessions.start(tmp_path, uid)
        monkeypatch.setattr(sessions, "OWNER", "next-process")
    else:
        def leave(page):
            page.get_by_label("Full name").fill("Unsaved edit")
            if cause == "expired":
                page.set_content("<h1>Your session has expired</h1>")
            else:
                page.close()
        run_window(tmp_path, monkeypatch, board, job, row, [("ready", leave)])
    assert sessions.status(tmp_path, uid) == cause
    def check(page):
        assert page.get_by_label("Full name").input_value() == "Example Candidate"
        page.close()
    run_window(tmp_path, monkeypatch, board, job, row, [("ready", check)])
    assert sessions.status(tmp_path, uid) == "closed"


def test_pause_all_restart_and_uncertain_lock(tmp_path, monkeypatch):
    _, job = setup(tmp_path, "Lever")
    uid = key(job)
    row = update(tmp_path, [job], job, None, dict(status=INPUT, fields=[]))
    for name in [uid, "second"]:
        sessions.start(tmp_path, name)
    sessions.pause_all(tmp_path)
    assert sessions.status(tmp_path, "second") == "paused"
    with pytest.raises(ValueError, match="Pause all"):
        prepare(tmp_path, [job], job, open_page=lambda: pytest.fail("opened"))
    monkeypatch.setattr(sessions, "OWNER", "restart")
    assert sessions.paused(tmp_path) and sessions.status(tmp_path, uid) == "restarted"
    sessions.pause_all(tmp_path, False)
    update_records(tmp_path, [job], lambda rows: reserve_attempt(rows, uid, row["version"], "unclear"))
    with pytest.raises(ValueError, match="attempt"):
        assisted.launch(tmp_path, [job], job, "unclear")
    monkeypatch.setattr("jobyukti.ui.application_review.saved_jobs", lambda _: [job])
    app = AppTest.from_string("from pathlib import Path\nfrom jobyukti.ui.application_review import render_queue\n"
                              f"render_queue(Path({str(tmp_path)!r}))").run()
    assert not app.exception
    assert any(b.label == "No, I haven't applied" for b in app.button)
    assert not any(b.label in {"Continue", "Reopen", "Fill application"} for b in app.button)


def test_private_page_has_no_raw_capture_or_answer(tmp_path, monkeypatch, caplog):
    _, job = setup(tmp_path, "Lever")
    board = MockBoard("Lever")
    board.html = BODY.replace("<button", '<label>Verification code<input value="private-test-marker"></label><button')
    from playwright.sync_api import Page
    monkeypatch.setattr(Page, "screenshot", lambda *a, **kw: pytest.fail("employer pixels captured"))
    row = prepare(tmp_path, [job], job, open_page=board.open)
    assert row["status"] == INPUT and not board.posts
    assert "private-test-marker" not in json.dumps(row) + caplog.text
    assert not row["fields"]


def test_unsupported_widget_stays_paused(tmp_path, monkeypatch):
    _, job = setup(tmp_path, "Lever")
    board = MockBoard("Lever")
    board.html = BODY.replace("<button", '<div role="combobox">Unusual picker</div><button')
    row = prepare(tmp_path, [job], job, open_page=board.open)
    run_window(tmp_path, monkeypatch, board, job, row, [("unknown", "continue"), ("unknown", "cancel")])


def test_private_gate_waits_for_direct_action(tmp_path):
    from jobyukti.website import check_website
    _, job = setup(tmp_path, "Lever")
    board = MockBoard("Lever")
    board.html = '<h1>Verification code</h1><input autocomplete="one-time-code">'
    result = check_website(job, open_page=board.open)
    assert result.assisted_url.endswith("/123/apply") and not result.url
    assert not records(tmp_path, [job]) and not board.posts
