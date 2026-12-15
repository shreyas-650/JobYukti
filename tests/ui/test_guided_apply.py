"""Job selection through review. All employer pages are served by local fixtures."""
from functools import partial
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from jobyukti import storage
from jobyukti.application_forms import HostedForm
from jobyukti.application_queue import INPUT, READY, auto_enabled, prepare, used_today
from jobyukti.profile.model import encode
from jobyukti.profile.store import read_profile
from jobyukti.ui import application_review, discovery, website
from jobyukti.ui.tracker import key, locked, records
from jobyukti.website import UNSUPPORTED
from tests.ui.test_application_automation import MockBoard, fact, setup


def jobs_screen(tmp_path, monkeypatch, platform, company="Example"):
    directory = tmp_path / "data"
    storage.initialize_storage(directory)
    monkeypatch.setattr(storage, "DATA_DIR", directory)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "private"))
    _, job = setup(directory, platform)
    job.update(employer=company, description="Internship", type="Internship", posted=None, last_checked="")
    (directory / "discovery/example.json").write_text(json.dumps(
        {"jobs": {"123": job}, "error": None, "last_success": None, "retry_at": 0}))
    monkeypatch.setattr(discovery, "COMPANIES", [
        SimpleNamespace(name=company, board="example", website="example.test", careers=job["url"], ats=platform)])
    board = MockBoard(platform)
    monkeypatch.setattr(website, "check_website", partial(website.check_website, open_page=board.open))
    for module in [discovery, application_review]:
        monkeypatch.setattr(module, "prepare", partial(prepare, open_page=board.open))
    monkeypatch.setattr(application_review, "approve", lambda *a, **kw: pytest.fail("sent a preview"))
    app = AppTest.from_file(str(Path(__file__).parents[2] / "jobyukti/ui/app.py"), default_timeout=90).run()
    next(b for b in app.sidebar.button if b.label == "Jobs").click().run()
    assert not app.exception and not app.error
    return app, directory, board, job


def click(app, label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception and not app.error


def test_apply_questions_update_and_manual_handoff(tmp_path, monkeypatch):
    app, directory, board, job = jobs_screen(tmp_path, monkeypatch, "Greenhouse")
    board.html = board.html.replace("<button", '<label>Favorite editor<input required></label><button')
    opened = []
    monkeypatch.setattr(application_review, "launch", lambda *a, **kw: opened.append(kw["form_url"]))
    click(app, "Apply")
    assert records(directory, [job])[key(job)]["status"] == INPUT
    assert board.posts == 0 and not opened and not auto_enabled(directory)
    assert not any(b.label == "Submit now" for b in app.button)
    next(w for w in app.text_input if w.label == "Favorite editor").set_value("Example Editor")
    click(app, "Confirm and save answers")
    assert not any(b.label == "Update application" for b in app.button)
    row = records(directory, [job])[key(job)]
    assert row["status"] == READY and row["fields"][-1]["value"] == "Example Editor"
    assert next(b for b in app.button if b.label == "Submit now").disabled
    click(app, "Fill application")
    assert opened == [row["form_url"]] and not board.posts
    assert not any(b.label == "Submit now" for b in app.button)
    assert records(directory, [job])[key(job)] == row and not locked(row)
    assert used_today(records(directory, [job])) == 0


def test_unsupported_apply_never_starts_a_form(tmp_path, monkeypatch):
    app, directory, board, job = jobs_screen(tmp_path, monkeypatch, "Lever")
    monkeypatch.setattr(website, "check_website", lambda _: UNSUPPORTED)
    click(app, "Apply")
    assert not records(directory, [job]) and not board.posts
    assert not any(b.label in {"Submit now", "Fill application", "Apply"} for b in app.button)
    assert any(b.label == "I applied manually" for b in app.button)
    click(app, "I applied manually")
    assert records(directory, [job])[key(job)]["reported_by"] == "user"
    click(app, "Undo I applied manually")
    click(app, "Skip")
    click(app, "Undo Skip")
    assert not locked(records(directory, [job])[key(job)]) and not board.posts


@pytest.mark.parametrize("platform, company, extra, expected", [
    ("Greenhouse", "HackerRank",
     '<label>When can you join the 3-6-month internship?<input required></label>', None),
    ("Greenhouse", "Enterpret", '<label>Website<input type="url" required></label>',
     "https://example.test/portfolio"),
    ("Lever", "CLO Virtual Fashion",
     '<label>Preferred work mode<select required><option>Office</option><option>Hybrid</option></select></label>',
     "Hybrid"),
    ("Lever", "Drivetrain",
     '<label>Can you work full-time?<input required aria-describedby="days"></label>'
     '<small id="days">Five days a week at our Bengaluru office</small>', None),
])
def test_employer_examples_stop_before_submission(tmp_path, monkeypatch, platform, company, extra, expected):
    """Representative controls only. The local test board has no real destination."""
    app, directory, board, job = jobs_screen(tmp_path, monkeypatch, platform, company)
    p, _ = read_profile(directory)
    p["facts"].update({name: fact(value) for name, value in {
        "Availability": "Immediately", "Preferred work types": "Hybrid",
        "Portfolio URL": "https://example.test/portfolio", "Available to work full-time": "Yes",
        "Form: Gender": "Example", "Form: Favorite color": "blue"}.items()})
    original = encode(p)
    (directory / "profile.json").write_bytes(original)
    board.html = board.html.replace("<button", extra + '<label>Gender<input></label><button')
    handed_off = []

    def open_offline(folder, jobs, selected, version, *, form_url):
        with board.open() as page:
            form = HostedForm(page, selected, form_url=form_url)
            fields = form.prepare(read_profile(folder)[0], assisted=True)
            assert fields[-2]["value"] == expected and fields[-1]["value"] is None
            assert page.get_by_label("Gender").input_value() == ""
            assert page.get_by_label("Email").input_value() == "candidate@example.test"
            assert not form.sent
            handed_off.append(version)

    monkeypatch.setattr(application_review, "launch", open_offline)
    click(app, "Apply")
    row = records(directory, [job])[key(job)]
    assert row["status"] == (INPUT if expected is None else READY)
    assert row["fields"][-2]["value"] == expected
    assert row["fields"][-1].get("sensitive") and not row["fields"][-1]["source"]
    if expected is None:
        assert not any(b.label == "Submit now" for b in app.button)
    assert not locked(row)
    click(app, "Fill application")
    assert handed_off == [row["version"]] and row == records(directory, [job])[key(job)]
    assert not board.posts and (directory / "profile.json").read_bytes() == original
    click(app, "I applied manually")
    click(app, "Applications")
    assert list(app.dataframe[0].value["Status"]) == ["Applied manually"]
    assert used_today(records(directory, [job])) == 1
    click(app, "Jobs")
    assert not any(b.label == "Apply" for b in app.button)
    click(app, "Undo I applied manually")
    assert any(b.label == "Apply" for b in app.button)
    assert not board.posts and not auto_enabled(directory)
