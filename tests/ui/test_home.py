from pathlib import Path

from streamlit.testing.v1 import AppTest

from jobyukti import storage

APP = Path(__file__).resolve().parents[2] / "jobyukti" / "ui" / "app.py"


def test_home_screen_on_first_visit_and_rerun(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    app = AppTest.from_file(str(APP), default_timeout=30).run(timeout=30)
    assert not app.exception
    assert app.title[0].value == "JobYukti"
    assert [m.label for m in app.metric] == ["Applied today", "Waiting for you", "Total applied"]
    database = tmp_path / "jobyukti.sqlite3"
    before = database.stat()
    app.run()
    assert not app.exception
    assert [m.label for m in app.metric] == ["Applied today", "Waiting for you", "Total applied"]
    assert database.stat().st_mtime_ns == before.st_mtime_ns

def test_confirm_edit_reopen(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path / "active")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "private"))
    app = AppTest.from_file(str(APP), default_timeout=30).run(timeout=30)
    next(b for b in app.sidebar.button if b.label == "Profile").click().run()

    def widget(widgets, label):
        return next(w for w in widgets if w.label == label)

    widget(app.text_area, "What degree are you studying for or have you completed?").set_value("B.Tech")
    widget(app.checkbox, "I confirm these details are correct.").check()
    widget(app.button, "Save detail").click().run()
    assert not app.exception and not app.error
    widget(app.text_area, "What jobs would you like?").set_value("Developer")
    widget(app.button, "Save job choices").click().run()
    widget(app.text_input, "New question").set_value("Available weekends?")
    widget(app.text_area, "Your answer").set_value("Sometimes")
    widget(app.button, "Save answer").click().run()
    app = AppTest.from_file(str(APP), default_timeout=30).run(timeout=30)
    next(b for b in app.sidebar.button if b.label == "Profile").click().run()
    assert not app.exception and not app.error
    assert widget(app.text_area, "What degree are you studying for or have you completed?").value == "B.Tech"
    assert widget(app.text_area, "What jobs would you like?").value == "Developer"
    widget(app.selectbox, "Choose an application question").select("Available weekends?").run()
    assert widget(app.text_area, "Your answer").value == "Sometimes"
    widget(app.text_area, "What degree are you studying for or have you completed?").set_value("B.E.")
    widget(app.button, "Save detail").click().run()
    from jobyukti.profile.store import read_profile
    fact = read_profile(storage.DATA_DIR)[0]["facts"]["Degree"]
    assert fact["confirmed_on"] is None
    assert fact["value"] == "B.E."


def test_resume_and_json_import_through_ui(tmp_path, monkeypatch):
    from jobyukti.profile.model import empty_profile, encode
    from jobyukti.profile.store import read_profile

    monkeypatch.setattr(storage, "DATA_DIR", tmp_path / "active")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "private"))
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    next(b for b in app.sidebar.button if b.label == "Profile").click().run()
    app.file_uploader[0].set_value(("resume.pdf", b"%PDF-fixture", "application/pdf")).run()
    next(b for b in app.button if b.label == "Attach resume").click().run()
    saved, revision = read_profile(storage.DATA_DIR)
    assert saved["resume"]["format"] == "pdf"
    assert not app.exception and not app.error

    def import_json(raw):
        app.file_uploader[1].set_value(("profile.json", raw, "application/json")).run()
        app.checkbox[-1].check().run()
        next(b for b in app.button if b.label == "Import profile").click().run()

    import_json(b"{}")
    assert app.error and read_profile(storage.DATA_DIR) == (saved, revision)
    profile = empty_profile()
    profile["preferences"]["Excluded employers"] = "Example Ltd"
    profile["answers"]["Start date?"] = "January"
    import_json(encode(profile))
    assert not app.exception and not app.error
    assert read_profile(storage.DATA_DIR)[0] == profile

def test_saved_experience_reaches_checker(tmp_path, monkeypatch):
    from jobyukti.profile.store import read_profile
    from jobyukti.matching.engine import evaluate

    monkeypatch.setattr(storage, "DATA_DIR", tmp_path / "active")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "private"))
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    next(b for b in app.sidebar.button if b.label == "Profile").click().run()
    next(w for w in app.text_input if w.label.startswith("Total years")).set_value("0")
    next(w for w in app.selectbox if w.label.startswith("Have you completed")).select("No")
    next(w for w in app.button if w.label=="Confirm and save experience answers").click().run()
    assert not app.exception and not app.error
    profile, _ = read_profile(storage.DATA_DIR)
    for rule in ["Minimum two years of experience.", "Requirements: Previous internship in a relevant engineering or backend/AI role."]:
        job = dict(title="Engineer", description=rule, full_text=rule, full_text_verified=True, employer="Example", url="https://example.org/jobs/1",status="Open")
        assert evaluate(job, profile).status == "Ineligible"


def test_home_opens_pending_question_and_saves_only_explicit_answers(tmp_path, monkeypatch):
    import json
    from jobyukti.profile.store import read_profile

    monkeypatch.setattr(storage, "DATA_DIR", tmp_path / "active")
    storage.DATA_DIR.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "private"))
    rows = {}
    for company in ("First", "Second"):
        rows[company] = dict(company=company, role="Intern", url="https://example.org",
                             status="Needs my input", fields=[
                                 dict(label=company + " question?", kind="text", required=True, source=""),
                                 dict(label="Optional question", kind="text", required=False, source="")])
    path = storage.DATA_DIR / "applications.json"
    path.write_text(json.dumps(rows))
    original = path.read_bytes()
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    [b for b in app.button if b.label == "Open"][1].click().run()
    next(w for w in app.text_input if w.label == "Second question?").set_value("Yes")
    next(b for b in app.button if b.label == "Confirm and save answers").click().run()
    assert not app.exception
    assert read_profile(storage.DATA_DIR)[0]["answers"] == {"Second question?": "Yes"}
    assert path.read_bytes() == original
    assert not any(w.label == "Second question?" for w in app.text_input)
    assert list(app.table[0].value["Status"]) == ["From profile", "Optional question"]
    assert any(e.label.startswith("Optional questions") for e in app.expander)
    next(b for b in app.sidebar.button if b.label == "Settings").click().run()
    assert not app.toggle[0].value
