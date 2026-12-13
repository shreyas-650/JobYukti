import json
from io import BytesIO

from jobyukti.matching import extractor
from jobyukti.matching.engine import evaluate
from tests.matching.test_matching import candidate, listing


def test_model_evidence_and_cache(tmp_path, monkeypatch):
    text = "Must know Python. Java is preferred."
    items = [dict(text="Python", type="skill", mandatory=True, evidence_quote="Must know Python"),
             dict(text="Java", type="skill", mandatory=False, evidence_quote="Java is preferred"),
             dict(text="Go", type="skill", mandatory=True, evidence_quote="Go required")]
    calls = []

    def respond(request, timeout):
        calls.append(json.loads(request.data))
        return BytesIO(json.dumps({"done_reason": "stop", "message": {"content": json.dumps(items)}}).encode())

    monkeypatch.setattr(extractor, "urlopen", respond)
    assert extractor.extract(text, tmp_path) == (items[:2], 1)
    assert extractor.extract(text, tmp_path) == (items[:2], 1)
    assert len(calls) == 1
    assert calls[0]["messages"][1]["content"] == text
    monkeypatch.setenv("JOBYUKTI_MODEL", "different-model")
    extractor.extract(text, tmp_path)
    assert len(calls) == 2


def test_akshora_duration_and_learning_do_not_require_prior_experience(monkeypatch):
    text = ("Join our engineering team for a 3 Months / 6 Months internship and gain real-world "
            "experience working on production applications")
    job = listing("Frontend Development Intern", text)
    profile = candidate()
    profile["facts"]["Years of work experience"] = dict(profile["facts"]["Skills"], value="0")
    assert evaluate(job, profile).status == "Needs review"
    monkeypatch.setenv("JOBYUKTI_EXTRACTOR", "llm")
    monkeypatch.setattr("jobyukti.matching.criteria.extract", lambda _: ([
        dict(text="3 Months / 6 Months internship", type="duration", mandatory=True,
             evidence_quote="3 Months / 6 Months internship"),
        dict(text="gain real-world experience", type="other", mandatory=False,
             evidence_quote="gain real-world experience")], 0))
    result = evaluate(job, profile)
    assert result.status == "Needs review"
    assert result.reasons == ["Confirm requirement: 3 Months / 6 Months internship"]


def test_fallback_failure_visible_and_blocks_eligibility(monkeypatch):
    def unavailable(_):
        raise OSError("offline")

    monkeypatch.setenv("JOBYUKTI_EXTRACTOR", "llm")
    monkeypatch.setattr("jobyukti.matching.criteria.extract", unavailable)
    result = evaluate(listing("Intern", "Requirements: No experience required."), candidate())
    assert result.status == "Needs review"
    assert any("fallback" in reason for reason in result.reasons)
