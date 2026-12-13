import pytest


@pytest.fixture(autouse=True)
def offline_extraction(monkeypatch):
    """The existing regression fixtures exercise the deterministic fallback."""
    monkeypatch.setenv("JOBYUKTI_EXTRACTOR", "rules")
