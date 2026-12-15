from streamlit.testing.v1 import AppTest

from jobyukti.ui.wording import display_name


def test_names_for_existing_records():
    assert [display_name(s) for s in ("Needs my input", "Ready to review", "Unclear - check manually",
                                      "Check requirements", "Applied manually")] == [
        "Answer questions", "Review application", "Did you apply?", "May be suitable", "Applied manually"]


def test_filter_names_and_hidden_diagnostics(tmp_path):
    app = AppTest.from_string("from pathlib import Path\nfrom jobyukti.ui.finder import ranked_jobs\n"
        "from jobyukti.ui.wording import show_problem\n"
        + f"ranked_jobs(Path({str(tmp_path)!r}), [])\n"
        + "show_problem(OSError('system detail 1234'))").run(timeout=30)
    assert not app.exception
    assert [w.label for w in app.checkbox] == [
        "Jobs in India", "Internships & fresher jobs", "Jobs for 2027 graduates", "Hide jobs that exclude my college"]
    assert all(w.value for w in app.checkbox)
    assert "1234" not in app.error[0].value
    assert app.expander[0].label == "Show error details"
    assert app.expander[0].text[0].value == "system detail 1234"
