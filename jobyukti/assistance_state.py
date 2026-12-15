"""Durable control signals only. Browser contents stay in the browser."""
from hashlib import sha256
import json
from tempfile import TemporaryDirectory
from pathlib import Path
from uuid import uuid4

from jobyukti.storage import file_lock


OWNER = uuid4().hex
ENDED = {"cancelled", "closed", "expired", "restarted", "changed", "failed"}
WAITING = {"captcha", "login", "code", "assessment", "private", "missing", "unknown", "paused", "ready"}


def _id(uid):
    return sha256(uid.encode()).hexdigest()


def _read(directory):
    path = directory / "assistance.json"
    if not path.exists():
        return {"paused": False, "sessions": {}}
    return json.loads(path.read_bytes())


def _change(directory, action):
    with file_lock(directory / ".assistance.lock"):
        data = _read(directory)
        result = action(data)
        with TemporaryDirectory(dir=directory) as staging:
            path = Path(staging) / "assistance.json"
            path.write_text(json.dumps(data), encoding="utf8")
            path.replace(directory / path.name)
        return result


def paused(directory):
    return _read(directory)["paused"]


def status(directory, uid):
    entry = _read(directory)["sessions"].get(_id(uid))
    if not entry:
        return ""
    if entry["owner"] != OWNER and entry["state"] not in ENDED:
        return "restarted"
    return entry["state"]


def require_running(directory):
    if paused(directory):
        raise ValueError("Please turn off Pause all before continuing.")


def start(directory, uid):
    token = uuid4().hex
    def begin(data):
        old = data["sessions"].get(_id(uid))
        if data["paused"]:
            raise ValueError("Please turn off Pause all before continuing.")
        if old and old["owner"] == OWNER and old["state"] not in ENDED:
            raise ValueError("Please use the already open form.")
        data["sessions"][_id(uid)] = dict(owner=OWNER, token=token, state="opening")
        return token
    return _change(directory, begin)


def current(directory, uid, token):
    entry = _read(directory)["sessions"].get(_id(uid))
    if not entry or entry["token"] != token or entry["owner"] != OWNER:
        return "cancelled"
    return entry["state"]


def publish(directory, uid, token, state):
    def change(data):
        entry = data["sessions"].get(_id(uid))
        if not entry or entry["token"] != token or entry["state"] in ENDED:
            return
        if entry["state"] == "paused" and state not in ENDED:
            return
        entry["state"] = state
    _change(directory, change)


def command(directory, uid, action):
    def change(data):
        entry = data["sessions"].get(_id(uid))
        if not entry:
            return
        if action == "dismiss" and (entry["state"] in ENDED or entry["owner"] != OWNER):
            del data["sessions"][_id(uid)]
        elif action == "cancel" and entry["state"] not in ENDED:
            entry["state"] = "cancelled"
        elif (action == "continue" and not data["paused"] and entry["owner"] == OWNER
              and entry["state"] in WAITING):
            entry["state"] = "checking"
    _change(directory, change)


def pause_all(directory, enabled=True):
    def change(data):
        data["paused"] = enabled
        if enabled:
            for entry in data["sessions"].values():
                if entry["state"] not in ENDED:
                    entry["state"] = "paused"
    _change(directory, change)
