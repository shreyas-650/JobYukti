"""Personal application notes, kept separately from the discovery snapshots."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from jobyukti.storage import file_lock

STATUSES = ("No action", "Saved", "Skipped", "Applied manually")


def read_actions(data_dir):
    try:
        return json.loads((data_dir / "job-actions.json").read_bytes())
    except FileNotFoundError:
        return {}


def set_action(data_dir, key, status):
    if status not in STATUSES:
        raise ValueError("Unknown job status.")
    with file_lock(data_dir / ".job-actions.lock"):
        actions = read_actions(data_dir)
        if status == "No action":
            actions.pop(key, None)
        else:
            actions[key] = status
        with TemporaryDirectory(dir=data_dir) as staging:
            pending = Path(staging) / "actions.json"
            pending.write_text(json.dumps(actions), encoding="utf-8")
            pending.replace(data_dir / "job-actions.json")
