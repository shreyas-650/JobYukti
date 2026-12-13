from pathlib import Path
from urllib.error import HTTPError

import pytest
from streamlit.testing.v1 import AppTest

from jobyukti import storage
from jobyukti.discovery import feeds
from jobyukti.discovery.companies import COMPANIES
from jobyukti.discovery.store import read, refresh, save_manual, search


GREEN = COMPANIES[0]
LEVER = next(company for company in COMPANIES if company.ats == "Lever")


def green_row(i):
    return dict(id=i, internal_job_id=900, requisition_id="req-1", title="Software intern",
                location={"name": "Bengaluru"}, first_published="2026-01-01", metadata=[],
                content="&lt;p&gt;Python &amp;amp; ML&lt;/p&gt;", absolute_url=f"https://example.org/job/{i}")


def green_sync(directory, rows, total=None):
    def source(company):
        return feeds.fetch(company, lambda url: {"jobs": rows, "meta": {"total": len(rows) if total is None else total}})
    return refresh(directory, GREEN, source)


def test_refresh_identity_closure_reopening_and_incomplete_sources(tmp_path):
    rows = [green_row(1), green_row(2)]
    for _ in range(3):
        s = green_sync(tmp_path, rows)
        assert set(s["jobs"]) == {"1", "2"}
        assert all(j["status"] == "Open" for j in s["jobs"].values())
    assert s["jobs"]["2"]["description"] == "Python & ML"
    assert green_sync(tmp_path, rows[:1], total=2)["jobs"] == s["jobs"]
    assert green_sync(tmp_path, [rows[0], rows[0]])["jobs"] == s["jobs"]
    rows[0]["title"] = "Software engineer intern"
    s = green_sync(tmp_path, rows[:1])
    assert s["jobs"]["1"]["title"] == rows[0]["title"]
    assert s["jobs"]["2"]["status"] == "Needs recheck"
    assert green_sync(tmp_path, [], total=2)["jobs"]["2"]["misses"] == 1
    assert green_sync(tmp_path, rows[:1])["jobs"]["2"]["status"] == "Closed"
    assert green_sync(tmp_path, rows)["jobs"]["2"]["status"] == "Open"
    assert len(search(s["jobs"].values(), "BENGALURU python intern")) == 2


def test_rate_limit_keeps_last_good_jobs_and_honors_pause(tmp_path):
    before = green_sync(tmp_path, [green_row(1)])
    def limited(company):
        raise feeds.RateLimit("120")
    after = refresh(tmp_path, GREEN, limited)
    assert after["error"] and after["jobs"] == before["jobs"]
    assert after["last_success"] == before["last_success"]
    assert refresh(tmp_path, GREEN, lambda c: pytest.fail("cooldown ignored")) == after


def test_transient_error_retries(monkeypatch):
    from io import BytesIO
    responses = iter([HTTPError("url", 503, "unavailable", {}, None), BytesIO(b"[]")])
    def get(*args, **kwargs):
        item = next(responses)
        if isinstance(item, Exception):
            raise item
        return item
    monkeypatch.setattr(feeds, "urlopen", get)
    monkeypatch.setattr(feeds.time, "sleep", lambda s: None)
    assert feeds.request_json("https://example.org") == []


def test_lever_complete_pages_and_repeated_page_rejection():
    page = [dict(id=str(i), text="Intern", categories={"location": "India", "commitment": "Internship"},
                 hostedUrl=f"https://example.org/jobs/{i}", descriptionPlain="Data science")
            for i in range(50)]
    urls = []
    def get(url):
        urls.append(url)
        return page if len(urls) == 1 else []
    assert len(feeds.fetch(LEVER, get)) == 50
    assert urls[-1].endswith("skip=50")
    with pytest.raises(ValueError, match="repeated"):
        feeds.fetch(LEVER, lambda url: page)


def test_manual_update_and_invalid_link(tmp_path):
    key = save_manual(tmp_path, "Example", "Intern", "https://example.org/jobs/1#apply")
    assert save_manual(tmp_path, "Example", "Intern", "https://example.org/jobs/1", posting_id="P") == key
    assert save_manual(tmp_path, "Example", "AI intern", "https://example.org/new", posting_id="P") == key
    assert len(read(tmp_path, "manual")["jobs"]) == 1
    assert read(tmp_path, "manual")["jobs"][key]["title"] == "AI intern"
    with pytest.raises(ValueError):
        save_manual(tmp_path, "X", "Intern", "javascript:alert(1)")


def test_ui_manual_save_search_and_registry(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "jobyukti/ui/app.py"), default_timeout=30).run()
    next(b for b in app.sidebar.button if b.label == "Jobs").click().run()
    def by_label(widgets, name):
        return next(w for w in widgets if w.label == name)
    by_label(app.text_input, "City or remote (optional)").set_value("Remote - India")
    by_label(app.text_input, "Company name").set_value("Example")
    by_label(app.text_input, "Job title").set_value("ML intern")
    by_label(app.text_input, "Official job link").set_value("https://example.org/jobs/7")
    by_label(app.checkbox, "I checked this job on the company's official careers page.").check()
    by_label(app.button, "Save job link").click().run()
    assert not app.error and not app.exception
    assert app.subheader[0].value == "ML intern"
    assert len(app.dataframe[0].value) >= 10
    by_label(app.text_input, "Search by job, skill, company or city").set_value("unlisted").run()
    assert not app.subheader and not app.exception

def test_full_lever_text_includes_salary_description_and_html_fallbacks():
    from jobyukti.discovery.text import lever_text
    row = {"description": "<p>Intro</p>", "lists": [{"text": "Requirements", "content": "<ul><li>SQL</li><li>Python</li></ul>"}],
           "salaryDescription": "<p>Minimum duration: two months</p>", "additional": "<p>On-site</p>"}
    assert lever_text(row).splitlines() == ["Intro", "Requirements", "SQL", "Python", "Minimum duration: two months", "On-site"]


def test_greenhouse_preserves_bullets_and_entities():
    from jobyukti.discovery.text import posting_text
    assert posting_text("&lt;ul&gt;&lt;li&gt;R&amp;amp;D&lt;/li&gt;&lt;li&gt;Python&lt;/li&gt;&lt;/ul&gt;") == "R&D\nPython"
