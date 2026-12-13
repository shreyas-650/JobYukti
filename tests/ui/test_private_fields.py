"""Sensitive answers stay on the employer page. All pages here are local fixtures."""
import pytest

from jobyukti.application_forms import resolve
from jobyukti.application_queue import INPUT, READY, approve, prepare, review_previews, update
from jobyukti.matching.form_answers import choice_fact, sensitive_question
from jobyukti.profile.model import empty_profile, encode
from jobyukti.ui.tracker import key
from tests.ui.test_application_automation import MockBoard, fact, setup


@pytest.mark.parametrize("label", [
    "Demographic survey", "Are you Hispanic/Latino?", "Your ethnicity", "Race",
    "Gender identity", "Disability status", "Protected veteran", "Date of birth", "dateOfBirth",
    "Are you at least 18?", "Religion", "Sexual orientation", "Citizenship",
    "Work authorisation", "Authorized to work?", "Eligible for employment?",
    "Will you need sponsorship?", "Visa status", "I consent", "Legal declaration",
    "I certify these statements are accurate", "I acknowledge the privacy policy", "I have read the notice",
    "Do you have the right to work?", "Pronouns", "EEO", "Your age",
])
def test_sensitive_even_if_saved(label):
    profile = empty_profile()
    profile["facts"]["Form: " + label] = fact("Yes")
    profile["facts"]["Choice: " + label] = choice_fact(["Yes", "No"], ["Yes"], False)
    assert sensitive_question(label)
    assert resolve(label, "text", profile) == (None, "")
    assert resolve(label, "select", profile, ["Yes", "No"]) == (None, "")
    assert resolve("Email", "email", {"facts": {"Email": fact("a@example.test")}},
                   section=label) == (None, "")


@pytest.mark.parametrize("options", [
    ["Male", "Female"], ["Asian", "White"], ["Under 18", "18+"], ["18–24", "25–34"],
    ["Hindu", "Muslim"], ["H-1B", "Other"], ["Yes", "No", "Prefer not to say"],
])
def test_sensitive_only_in_choices(options):
    p = empty_profile()
    p["facts"]["Choice: Select one"] = choice_fact(options, options[:1], False)
    assert resolve("Select one", "radio", p, options) == (None, "")


@pytest.mark.parametrize("label", [
    "Preferred language", "Full name", "Email", "Graduation year", "Current location",
    "Website", "Can you work from Bengaluru?", "Can you relocate?", "Portfolio URL",
    "Do you have 18+ months of work experience?", "How do you debug race conditions?",
])
def test_routine_fields_are_not_sensitive(label):
    assert not sensitive_question(label, ["Yes", "No"], "Application information")


@pytest.mark.parametrize("required", [True, False])
def test_greenhouse_survey_and_section_boundary(tmp_path, required):
    profile, job = setup(tmp_path, "Greenhouse")
    for name in ("Select one", "Are you Hispanic/Latino?"):
        profile["facts"]["Choice: " + name] = choice_fact(["Yes", "No"], ["Yes"], False)
    (tmp_path / "profile.json").write_bytes(encode(profile))
    mock = MockBoard("Greenhouse")
    mock.html = f"""<form id="application_form">
    <div><h2>Voluntary self-identification</h2></div>
    <label>Select one<select name="a" {'required' if required else ''}><option>Yes</option><option>No</option></select></label>
    <label>Are you Hispanic/Latino?<select name="b"><option>Yes</option><option>No</option></select></label>
    <h2>Contact details</h2><label>Email<input required></label>
    <button>Submit application</button></form>"""
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    assert row["status"] == (INPUT if required else READY), row["reason"]
    first, second, email = row["fields"]
    assert all(f["sensitive"] and f["manual"] and not f["source"] and f["value"] is None
               for f in [first, second])
    assert email["value"] == "candidate@example.test"
    assert mock.posts == 0


def test_lever_location_legacy_answer_and_unclear_fields(tmp_path):
    profile, job = setup(tmp_path, "Lever")
    old = "Current location ✱No location found. Try entering a different locationLoading..."
    profile["facts"]["Form: " + old] = fact("Example City")
    (tmp_path / "profile.json").write_bytes(encode(profile))
    mock = MockBoard("Lever")
    mock.html = """<meta charset="utf-8"><form id="application-form">
    <div class="application-question"><label><div class="application-label">Current location ✱</div>
    <div class="application-field"><input name="location"><div class="dropdown-container">
    No location found. Try entering a different location</div></div></label></div>
    <label>Email <small>Enter a valid email</small><span id="tip">Your best address</span>
    <span role="alert">This field is required</span><input aria-describedby="tip" required></label>
    <input name="email" required><label for="x">Phone</label><label for="x">Email</label><input id="x">
    <button>Submit application</button></form>"""
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    location, email, unnamed, ambiguous = row["fields"]
    assert (location["label"], location["value"]) == ("Current location", "Example City")
    assert (email["label"], email["value"]) == ("Email", "candidate@example.test")
    assert all(f["manual"] and not f["label"] and not f["source"] for f in (unnamed, ambiguous))
    assert row["status"] == INPUT and mock.posts == 0


def test_revoke_legacy_approval_without_changing_history(tmp_path):
    profile, job = setup(tmp_path, "Lever")
    field = dict(kind="text", label="Select one", section="Demographics", required=False,
                 source="profile.json", value="Example")
    row = update(tmp_path, [job], job, None, dict(status=READY, signature="old", fields=[field],
                                                screenshot="old.png", revision="v1"))
    before = (tmp_path / "applications.json").read_bytes()
    applied = dict(row, status="Applied")
    view = review_previews({key(job): row, "past": applied}, profile, "v1")
    draft = view[key(job)]
    assert draft["status"] == INPUT and not draft["signature"] and not draft["screenshot"]
    assert draft["fields"][0]["value"] is None and view["past"] == applied
    with pytest.raises(ValueError, match="Prepare"):
        approve(tmp_path, [job], job, row["version"], open_page=lambda: pytest.fail("opened browser"))
    assert (tmp_path / "applications.json").read_bytes() == before


def test_city_search_without_options_does_not_hide_the_other_questions(tmp_path):
    _, job = setup(tmp_path, "Greenhouse")
    mock = MockBoard("Greenhouse")
    mock.html = """<form class="application--form">
      <input aria-label="Location (City)" role="combobox" aria-autocomplete="list" aria-required="true">
      <label>Email<input type="email" required></label>
      <input aria-label="Phone" id="ambiguous" required><label for="ambiguous">Email</label>
      <button>Submit application</button></form>"""
    row = prepare(tmp_path, [job], job, open_page=mock.open)
    city, email, unclear = row["fields"]
    assert city["manual"] and city["required"] and not city["source"]
    assert email["value"] == "candidate@example.test"
    assert unclear["manual"] and not unclear["label"] and not unclear["source"]
    assert row["status"] == INPUT and mock.posts == 0
