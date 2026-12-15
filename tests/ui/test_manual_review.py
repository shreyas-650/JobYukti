from jobyukti.matching.actions import set_action
from jobyukti.matching.review import allowed_by_posting, confirmed_answer, early_career
from jobyukti.ui.finder import in_india
from jobyukti.ui.tracker import records, save


def test_only_explicit_filters_hide_jobs():
    job = dict(title="Graduate Engineer Trainee", location="Remote - India",
               full_text="Requirements\n5 years of Python experience")
    assert in_india(job) and early_career(job)
    assert allowed_by_posting(job, "Example College", True, True)
    assert not in_india(dict(job, location="Indiana, USA"))
    assert early_career(dict(job, title="Developer", level="0–1"))
    assert not allowed_by_posting(dict(job, graduation_years=[2026]), "", True, True)
    assert allowed_by_posting(dict(job, graduation_years=[2026, 2027]), "", True, True)
    restricted = dict(job, full_text="From IIT / NIT / IIIT only")
    assert not allowed_by_posting(restricted, "Example College", True, True)
    assert allowed_by_posting(restricted, "", True, True)
    assert allowed_by_posting(restricted, "Example College", True, False)
    assert not allowed_by_posting(dict(job, excluded_institutions=["Example College"]), "Example College", True, True)


def test_application_record_shared_across_locations(tmp_path):
    first = dict(_key="a", employer="Example", title="Backend Intern", url="https://example.org/a")
    second = dict(first, _key="b", title="Backend  Intern", url="https://example.org/b")
    jobs = [first, second]
    set_action(tmp_path, "a", "Applied manually")
    set_action(tmp_path, "b", "Saved")
    previous, = records(tmp_path, jobs).values()
    assert previous["status"] == "Applied manually" and previous["applied"] == ""
    save(tmp_path, jobs, second, {"notes": "Check deadline"})
    updated, = records(tmp_path, jobs).values()
    assert updated["notes"] == "Check deadline" and updated["status"] == "Applied manually"


def test_checklist_distinguishes_answers_from_related_skills():
    assert confirmed_answer("Knows SQL", {"Requirement: knows sql": "No"}) == "No"
    assert confirmed_answer("Familiar with JS", {"Skills": "JavaScript"}).startswith("Related confirmed")
    assert confirmed_answer("Can travel", {}) == "No confirmed answer"
