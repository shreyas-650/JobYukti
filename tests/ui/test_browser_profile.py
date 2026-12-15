"""Browser regression. Normal pytest runs use a private copy of the running app."""
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

from jobyukti.storage import DATA_DIR
from jobyukti.profile.store import backup_root


def exercise(url, data, receipt=True, after_save=None):
    path = data / "profile.json"
    original = path.read_bytes()
    initial = json.loads(original)
    root = backup_root(data)
    old = set(root.glob("*/profile.json"))
    written = set()
    def read_facts():
        raw = path.read_bytes()
        return json.loads(raw)["facts"]

    with TemporaryDirectory(dir=data) as staging:
        copy = Path(staging) / "profile.json"
        copy.write_bytes(original)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="msedge" if os.name == "nt" else "chromium")
                page = browser.new_page()
                page.goto(url)
                page.get_by_text("Profile", exact=True).first.click()
                page.get_by_role("tab", name="About me").click()
                page.get_by_role("button", name="Save detail", exact=True).wait_for()
                page.wait_for_timeout(800)
                def choose(label, option):
                    from playwright.sync_api import TimeoutError as BrowserTimeout, expect
                    widget = page.get_by_role("combobox", name=label)
                    for attempt in range(3):
                        current = widget.input_value()
                        if (option.search(current) if isinstance(option, re.Pattern) else current == option):
                            return
                        widget.click()
                        choice = page.get_by_role("option", name=option, exact=isinstance(option, str)).first
                        try:
                            choice.click(timeout=3000)
                            expect(widget).to_have_value(option)
                            return
                        except BrowserTimeout:
                            # A Streamlit rerun can replace the widget and close its menu.
                            if attempt == 2:
                                raise
                            widget.press("Escape")
                page.get_by_role("textbox", name=re.compile("Total years")).fill("0")
                choose(re.compile("Have you completed"), "No")
                page.get_by_role("button", name="Confirm and save experience answers").click()
                page.get_by_text(re.compile("^Saved[:.]")).first.wait_for(timeout=15000)
                written.add(path.read_bytes())
                facts = read_facts()
                assert facts["Years of work experience"]["value"] == "0"
                assert facts["Previous engineering internship"]["value"] == "No"
                if receipt:
                    page.get_by_text(re.compile(r"Saved: .*0.*No at ")).wait_for()
                page.get_by_text("Answer a requirement from a saved job", exact=True).click()
                choose("Choose a job to review", re.compile("Engineering Intern.*Drivetrain.*India"))
                field = page.get_by_role("combobox", name="Which requirement can you confirm?")
                from playwright.sync_api import expect
                expect(field).to_have_value(re.compile("Academic Background", re.I))
                key = "Requirement: " + " ".join(field.input_value().casefold().split())
                choose("Do you meet this whole requirement?", "No")
                page.get_by_text("I confirm these details are correct.", exact=True).click()
                page.get_by_role("button", name="Save detail", exact=True).click()
                page.wait_for_timeout(300)
                for _ in range(60):
                    if read_facts().get(key, {}).get("value") == "No":
                        break
                    time.sleep(.1)
                written.add(path.read_bytes())
                assert read_facts()[key]["value"] == "No" and read_facts()[key]["confirmed_on"]
                if receipt:
                    page.get_by_text(re.compile("Saved: No at ")).wait_for()
                if after_save:
                    after_save()
        finally:
            current = path.read_bytes()
            # Restore only when differences are confined to the fields exercised above.
            check = json.loads(current)
            allowed = {"Years of work experience", "Previous engineering internship", locals().get("key")}
            for k in allowed:
                if k in initial["facts"]:
                    check["facts"][k] = initial["facts"][k]
                else:
                    check["facts"].pop(k, None)
            assert check == initial, "Concurrent profile edit detected. Preserve it."
            written.add(current)
            copy.replace(path)
            assert path.read_bytes() == original
            for snapshot in set(root.glob("*/profile.json")) - old:
                if snapshot.read_bytes() in written:
                    snapshot.unlink()
                    (snapshot.parent / "jobyukti.sqlite3").unlink()
                    snapshot.parent.rmdir()


import pytest


@pytest.fixture
def browser_app(tmp_path):
    project = tmp_path / "project"
    shutil.copytree(DATA_DIR.parent / "jobyukti", project / "jobyukti")
    data = project / "data"
    (data / "discovery").mkdir(parents=True)
    from jobyukti.profile.model import empty_profile, encode
    (data / "profile.json").write_bytes(encode(empty_profile()))
    job = dict(title="Engineering Intern", employer="Drivetrain", location="India", status="Open", misses=0,
               url="https://jobs.lever.co/drivetrain/example", description="Requirements: Academic Background in CS.", full_text="Requirements: Academic Background in CS.", full_text_verified=True)
    (data / "discovery/drivetrain.json").write_text(json.dumps({"jobs": {"example": job}, "retry_at": 0}))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    server = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "jobyukti/ui/app.py",
                               "--server.headless=true", "--server.address=127.0.0.1", f"--server.port={port}"], cwd=project,
                              env={**os.environ, "PYTHONPATH": str(project), "LOCALAPPDATA":str(tmp_path)})
    try:
        for _ in range(80):
            try:
                with urlopen(url + "/_stcore/health", timeout=1):
                    break
            except OSError:
                time.sleep(.15)
        yield url, data, job
    finally:
        server.terminate()
        server.wait(timeout=10)




def test_browser_profile_saves(browser_app):
    url, data, job = browser_app
    def rediscover():
        from jobyukti.discovery.companies import COMPANIES
        from jobyukti.discovery.store import refresh
        from jobyukti.matching.engine import evaluate
        from jobyukti.profile.store import read_profile
        company = next(c for c in COMPANIES if c.board == "drivetrain")
        state = refresh(data, company, fetch_jobs=lambda _: {"replacement-id": dict(job, posting_id="replacement-id")})
        result = evaluate(state["jobs"]["replacement-id"], read_profile(data)[0])
        assert result.status == "Ineligible"
        assert "Does not meet: Academic Background in CS" in result.reasons
    exercise(url, data, after_save=rediscover)

def test_two_visible_skill_suggestions(browser_app):
    from playwright.sync_api import expect
    from jobyukti.profile.model import empty_profile, encode
    url, data, job = browser_app
    profile = empty_profile()
    profile["facts"]["Skills"] = dict(value="RAG, tool-calling agents, LLMs, prompt engineering",
                                      source="Test", confirmed_on="2025-01-01", expires_on=None)
    raw = encode(profile)
    (data / "profile.json").write_bytes(raw)
    clauses = ["AI/ML Exposure: Familiarity with concepts such as RAG, Agentic AI, and LLMs",
               "Working knowledge of modern LLMs \u2014 prompting, fine-tuning, retrieval, agents, or evaluation"]
    for board, company, clause in zip(["drivetrain", "enterpret"], ["Drivetrain", "Enterpret"], clauses):
        row = dict(job, employer=company, title="Software Engineering Intern", description="Requirements: " + clause, full_text="Requirements: " + clause)
        (data / "discovery" / (board + ".json")).write_text(json.dumps({"jobs": {board: row}}))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge" if os.name == "nt" else "chromium")
        page = browser.new_page()
        page.goto(url)
        for _ in range(2):
            page.get_by_text("Profile", exact=True).first.click()
            expect(page.get_by_role("heading", name="Skill suggestions (2)")).to_be_visible()
            for clause in clauses:
                widget = page.get_by_role("combobox", name=clause, exact=True)
                expect(widget).to_be_visible()
                expect(widget).to_have_value("Yes")
            expect(page.get_by_role("button", name="Confirm all suggested")).to_be_visible()
            page.reload()
    assert (data / "profile.json").read_bytes() == raw


def test_manual_application_and_tracker(browser_app):
    from playwright.sync_api import expect
    url, data, job = browser_app
    if (DATA_DIR / "discovery/drivetrain.json").exists() and (DATA_DIR / "profile.json").exists():
        shutil.copytree(DATA_DIR / "discovery", data / "discovery", dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("*.lock"))
        (data / "profile.json").write_bytes((DATA_DIR / "profile.json").read_bytes())
    else:
        job.update(posting_id="example", source="Lever", posted=None, last_checked="", type="Internship")
        (data / "discovery/drivetrain.json").write_text(json.dumps({
            "jobs": {"example": job}, "last_success": None, "error": None, "retry_at": 0}))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge" if os.name == "nt" else "chromium")
        page = browser.new_page()
        page.goto(url)
        page.get_by_text("Jobs", exact=True).first.click()
        page.get_by_role("textbox", name="Search by job, skill, company or city").fill("Drivetrain")
        page.get_by_role("textbox", name="Search by job, skill, company or city").press("Enter")
        job = page.get_by_role("combobox", name="Choose a job")
        expect(job).to_be_visible()
        expect(page.get_by_role("link", name="Open company website")).to_have_attribute("href", re.compile(r"lever\.co/drivetrain/"))
        expect(page.get_by_role("button", name="Apply", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Fill application")).to_have_count(0)
        draft = page.get_by_role("textbox", name="Cover note draft")
        page.wait_for_function("""() => {
            const drafts = document.querySelectorAll('textarea[aria-label="Cover note draft"]');
            return drafts.length === 1 && drafts[0].value.startsWith('Hello Drivetrain team');
        }""")
        page.get_by_text("Review the requirements", exact=True).click()
        page.get_by_text("Cover note, dates and manual tracking", exact=True).click()
        from jobyukti.matching.review import confirmed_answer, review
        from jobyukti.profile.model import confirmed_facts
        from jobyukti.profile.store import read_profile
        link = page.get_by_role("link", name="Open company website").get_attribute("href")
        page.context.route(link, lambda r: r.fulfill(content_type="text/html", body="Company website"))
        with page.expect_popup() as popup:
            page.get_by_role("link", name="Open company website").click()
        popup.value.close()
        journal = data / "applications.json"
        assert not journal.exists() or not json.loads(journal.read_bytes())
        saved = json.loads((data / "discovery/drivetrain.json").read_bytes())["jobs"]
        posting = next(j for j in saved.values() if j["url"] == link)
        profile = read_profile(data)[0]
        _, items = review(posting, profile, data)
        item = next(i for i in items if i["mandatory"] and i["evidence_quote"])
        expect(page.get_by_role("checkbox", name=item["text"], exact=True)).to_be_visible()
        # The short offline fixture repeats the same sentence in the collapsed full posting.
        review_section = page.locator("details").filter(has=page.get_by_text("Review the requirements", exact=True))
        expect(review_section.get_by_text(item["evidence_quote"], exact=True).first).to_be_visible()
        evidence = "Required · " + confirmed_answer(item["text"], confirmed_facts(profile))
        expect(page.get_by_text(evidence, exact=True).first).to_be_visible()
        draft.fill("My edited cover note")
        page.get_by_role("textbox", name="My notes").fill("Recorded in the browser test")
        page.get_by_role("button", name="I applied manually", exact=True).click()
        expect(page.get_by_text("recorded as Applied manually.", exact=False)).to_be_visible(timeout=20000)
        page.get_by_text("Applications", exact=True).first.click()
        expect(page.get_by_role("heading", name="Application tracker")).to_be_visible()
        with page.expect_download() as download:
            page.get_by_role("button", name="Export tracker to CSV").click()
        import csv
        from jobyukti.ui.tracker import today
        with open(download.value.path(), encoding="utf-8-sig", newline="") as f:
            row, = list(csv.DictReader(f))
        assert (row["Company"], row["Status"], row["Applied date"]) == ("Drivetrain", "Applied manually", today())
        assert row["Notes"] == "Recorded in the browser test"
        record, = json.loads((data / "applications.json").read_bytes()).values()
        assert record["cover"] == "My edited cover note"
        assert record["reported_by"] == "user" and "proof" not in record
        page.get_by_role("button", name="Undo I applied manually").click()
        expect(page.get_by_role("button", name="Undo I applied manually")).to_have_count(0)
        record, = json.loads((data / "applications.json").read_bytes()).values()
        assert record["status"] == "Saved" and not record.get("ever_applied")
        browser.close()
