"""Offline job-specific website checks, manual reports and corrections."""
import json
from contextlib import contextmanager

import pytest
from streamlit.testing.v1 import AppTest

from jobyukti.application_forms import browser_page
from jobyukti.application_queue import READY, prepare, used_today, reserve_attempt
from jobyukti.assisted import decision
from jobyukti.ui import application_review, website
from jobyukti.ui.tracker import (UNCLEAR, confirm_outcome, key, locked, records, save,
                                 today, undo_decision)
from jobyukti.website import RETRY, UNSUPPORTED, check_website
from tests.ui.test_application_automation import MockBoard, setup


COMPANY = "https://careers.example.test/roles/123"
GH = "https://job-boards.greenhouse.io/example/jobs/123"
LEVER = "https://jobs.lever.co/example/123/apply"


def pages(routes):
    @contextmanager
    def open_page():
        with browser_page() as page:
            def serve(route):
                assert route.request.method == "GET"
                content = routes.get(route.request.url)
                if content is None:
                    route.abort()
                elif isinstance(content, int):
                    route.fulfill(status=content, body="Unavailable")
                else:
                    route.fulfill(content_type="text/html", body=content)
            page.context.route("**/*", serve)
            yield page
    return open_page


@pytest.mark.parametrize("platform, hosted, wrapper", [
    ("Greenhouse", GH, None), ("Lever", LEVER, None),
    ("Greenhouse", GH, f'<iframe src="{GH}"></iframe>'),
    ("Greenhouse", GH, '<iframe src="https://boards.greenhouse.io/embed/job_app?for=example&amp;token=123"></iframe>'),
    ("Lever", LEVER, '<a href="https://jobs.lever.co/example/123">Apply</a>'),
    ("Lever", LEVER, f'<iframe src="{LEVER}"></iframe>'),
])
def test_read_before_fill_and_keep_company_link(tmp_path, platform, hosted, wrapper):
    _, job = setup(tmp_path, platform)
    if wrapper:
        job["url"] = COMPANY
        (tmp_path / "discovery/example.json").write_text(json.dumps({"jobs": {"123": job}}))
    open_page = pages({COMPANY: wrapper, hosted: MockBoard(platform).html})
    state = check_website(job, open_page=open_page)
    assert state.status == "Supported" and state.url == hosted
    assert not (tmp_path / "applications.json").exists()
    row = prepare(tmp_path, [job], job, form_url=state.url, open_page=open_page)
    assert row["status"] == READY and row["url"] == job["url"] and row["form_url"] == hosted
    assert not locked(row) and used_today({key(job): row}) == 0


@pytest.mark.parametrize("url, body, status", [
    (COMPANY, "<h1>Apply on our own form</h1>", "Not supported"),
    (COMPANY, f'<a href="{GH}4">Different job</a>', "Not supported"),
    (COMPANY, f'<iframe src="{GH.replace("example", "different")}"></iframe>', "Not supported"),
    (GH, '<form id="application_form"><input name="email"><button>Submit</button></form>', "Not supported"),
    (GH, '<form id="application_form"><label>Email<input></label></form>', "Not supported"),
    (GH, 404, "Closed"), (COMPANY, 410, "Closed"),
    (COMPANY, "This job is no longer available.", "Closed"),
    (GH, 503, "Could not check"), (COMPANY, None, "Could not check"),
    (GH, '<p>Sign in to apply</p>', "Could not check"),
])
def test_unreadable_forms_never_offer_autofill(tmp_path, url, body, status):
    _, job = setup(tmp_path, "Greenhouse")
    job["url"] = url
    result = check_website(job, open_page=pages({url: body}))
    assert result.status == status and not result.url
    assert records(tmp_path, [job]) == {}


def test_closed_and_timeout(tmp_path):
    _, job = setup(tmp_path, "Lever")
    def timeout():
        raise TimeoutError("temporary")
    assert check_website(job, open_page=timeout) == RETRY
    assert check_website(dict(job, status="Closed"), open_page=lambda: pytest.fail("opened")).status == "Closed"


@pytest.mark.parametrize("heading, status", [("Software Intern", "Supported"), ("Accountant", "Not supported")])
def test_manual_link_requires_matching_title(tmp_path, heading, status):
    _, job = setup(tmp_path, "Greenhouse")
    job.update(url=COMPANY, source="Manual", _key="manual/link", posting_id="")
    mock = pages({COMPANY: f'<a href="{GH}">Apply</a>',
                  GH: f"<h1>{heading}</h1>" + MockBoard("Greenhouse").html})
    assert check_website(job, open_page=mock).status == status


@pytest.mark.parametrize("action", ["Applied manually", "Skipped"])
def test_report_undo_and_stale_duplicate(tmp_path, action):
    _, job = setup(tmp_path, "Greenhouse")
    other = dict(job, location="Delhi", title="SOFTWARE  INTERN", _key="example/444")
    jobs = [job, other]
    uid = key(job)
    save(tmp_path, jobs, job, {"status": action, "notes": "retain"})
    rows = records(tmp_path, jobs)
    row = rows[uid]
    assert row["reported_by"] == "user" and not row.get("proof")
    assert used_today(rows) == int(action == "Applied manually")
    assert locked(rows[key(other)]) == (action == "Applied manually")
    with pytest.raises(ValueError):
        save(tmp_path, jobs, other, {"status": "Applied manually"})
    with pytest.raises(ValueError):
        prepare(tmp_path, jobs, other, open_page=lambda: pytest.fail("opened"))
    undo_decision(tmp_path, jobs, uid, row["version"])
    undone = records(tmp_path, jobs)[uid]
    assert undone["notes"] == "retain" and not locked(undone) and undone["status"] == "Saved"
    assert used_today(records(tmp_path, jobs)) == 0
    with pytest.raises(ValueError):
        undo_decision(tmp_path, jobs, uid, row["version"])
    decision(tmp_path, jobs, uid, undone["version"], "Applied manually", "report")
    assert used_today(records(tmp_path, jobs)) == 1


def test_undo_report_restores_uncertainty_and_proof(tmp_path):
    _, job = setup(tmp_path, "Lever")
    uid = key(job)
    before = dict(status=UNCLEAR, version="a", proof="attempt.png", attempt_day=today())
    (tmp_path / "applications.json").write_text(json.dumps({uid: before}))
    confirm_outcome(tmp_path, [job], uid, "a", True)
    after = records(tmp_path, [job])[uid]
    undo_decision(tmp_path, [job], uid, after["version"])
    current = records(tmp_path, [job])[uid]
    assert current["status"] == UNCLEAR and current["proof"] == "attempt.png" and locked(current)
    assert used_today({uid: current}) == 1


def test_manual_reports_use_the_daily_limit(tmp_path):
    _, job = setup(tmp_path, "Lever")
    for n in range(10):
        save(tmp_path, [job], dict(job, title=f"Role {n}"), {"status": "Applied manually"})
    rows = records(tmp_path, [job])
    rows[key(job)] = dict(status=READY, version="review")
    with pytest.raises(ValueError, match="Daily limit"):
        reserve_attempt(rows, key(job), "review", "attempt")


def test_review_retry_and_unsupported_choices(tmp_path, monkeypatch):
    _, job = setup(tmp_path, "Greenhouse")
    save(tmp_path, [job], job, {"notes": "keep"})
    results = iter([RETRY, UNSUPPORTED])
    monkeypatch.setattr(website, "check_website", lambda _: next(results))
    monkeypatch.setattr(application_review, "saved_jobs", lambda _: [job])
    app = AppTest.from_string("from pathlib import Path\nfrom jobyukti.ui.application_review import render_queue\n"
                              + f"render_queue(Path({str(tmp_path)!r}))", default_timeout=30).run()
    for action in ["Check again", "Skip", "Undo Skip", "I applied manually", "Undo I applied manually"]:
        assert not any(b.label in {"Submit now", "Fill application", "Update application"} for b in app.button)
        next(b for b in app.button if b.label == action).click().run()
        assert not app.exception and not app.error
    assert not locked(records(tmp_path, [job])[key(job)])
