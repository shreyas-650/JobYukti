import base64
from copy import deepcopy
from datetime import date

import pytest

from jobyukti.profile import store
from jobyukti.profile.model import FACTS, PAY_FIELDS, PREFERENCES, confirmed_facts, decode, empty_profile, encode
from jobyukti.storage import initialize_storage


def example():
    profile = empty_profile()
    for field in FACTS:
        profile["facts"][field] = {"value": "Example " + field, "source": "Manual entry",
                                    "confirmed_on": "2025-01-01", "expires_on": None}
        if field in PAY_FIELDS:
            profile["facts"][field].update(value="5000", role="Internship", currency="INR",
                                           period="Monthly", basis="Stipend")
    profile["preferences"] = {p: "Sample " + p for p in PREFERENCES}
    profile["answers"]["Can you relocate?"] = "Within Pune."
    profile["resume"] = {"format": "pdf", "content": base64.b64encode(b"fixture").decode()}
    return profile


def test_portable_profile_and_matching_gate():
    profile = example()
    assert decode(encode(profile)) == profile
    assert set(confirmed_facts(profile)) == set(FACTS)
    profile["facts"]["Skills"]["confirmed_on"] = None
    profile["facts"]["Availability"]["expires_on"] = "2025-03-05"
    del profile["facts"]["Work authorization"]
    eligible = confirmed_facts(profile, date(2025, 3, 6))
    assert set(eligible) == set(FACTS) - {"Skills", "Availability", "Work authorization"}
    assert "Availability" in confirmed_facts(profile, date(2025, 3, 5))


@pytest.mark.parametrize("change", [
    lambda p: p.update(version=3),
    lambda p: p["facts"]["Degree"].update(confirmed_on="2999-01-01"),
    lambda p: p["facts"]["Branch"].update(source=" "),
    lambda p: p["resume"].update(content="!!!"),
    lambda p: p["preferences"].update(Skills="invented"),
])
def test_rejects_invalid_import(change):
    profile = example()
    change(profile)
    with pytest.raises(ValueError):
        encode(profile)


def test_save_edit_backup_restore_and_conflict(tmp_path, monkeypatch):
    active, backups = tmp_path / "active", tmp_path / "backups"
    database = initialize_storage(active)
    profile = example()
    first = store.save_profile(active, profile, None, backups)
    original, revision = store.read_profile(active)
    changed = deepcopy(original)
    changed["answers"].clear()
    second = store.save_profile(active, changed, revision, backups)
    assert first != second
    with pytest.raises(ValueError, match="another session"):
        store.save_profile(active, original, revision, backups)
    for bundle, expected in [(first, original), (second, changed)]:
        recovered = tmp_path / ("restored-" + bundle.name)
        store.restore(bundle, recovered)
        assert store.read_profile(recovered)[0] == expected
        assert (recovered / database.name).read_bytes() == database.read_bytes()
        with pytest.raises(ValueError, match="new restore"):
            store.restore(bundle, recovered)
    assert store.snapshot(active, backups).is_dir()
    current, revision = store.read_profile(active)
    assert store.save_profile(active, current, revision, backups) is None

    def fail_copy(*args):
        raise OSError("disk full")

    monkeypatch.setattr(store, "_copy_database", fail_copy)
    with pytest.raises(OSError, match="disk full"):
        store.save_profile(active, original, revision, backups)
    assert store.read_profile(active) == (current, revision)
    assert len(list(backups.iterdir())) == 3
