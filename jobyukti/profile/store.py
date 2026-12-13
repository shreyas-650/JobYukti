"""Save profiles atomically and pair each revision with a local database snapshot."""

import argparse
import csv
import hashlib
import os
import sqlite3
import subprocess
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from uuid import uuid4

from jobyukti.profile.model import decode, empty_profile, encode
from jobyukti.storage import DATA_DIR, file_lock, initialize_storage


def backup_root(data_dir):
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".local" / "share"))
    workspace = hashlib.sha256(os.fsencode(data_dir.resolve())).hexdigest()[:16]
    return base / "JobYukti" / "backups" / workspace


def read_profile(data_dir):
    try:
        raw = (data_dir / "profile.json").read_bytes()
    except FileNotFoundError:
        return empty_profile(), None
    return decode(raw), hashlib.sha256(raw).hexdigest()


def _private_dir(directory):
    if os.name == "nt":
        user = subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"],
                                       text=True, encoding="oem")
        sid = next(csv.reader(user.splitlines()))[-1]
        subprocess.run(["icacls", str(directory), "/inheritance:r", "/grant:r",
                        f"*{sid}:(OI)(CI)F"], check=True, capture_output=True)
    else:
        directory.chmod(0o700)


def _copy_database(source, target):
    with (closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src,
          closing(sqlite3.connect(target)) as dst):
        src.backup(dst)


def _snapshot(data_dir, raw, root):
    root = root.resolve()
    if root.is_relative_to(data_dir.resolve()):
        raise ValueError("Choose a backup directory outside active storage.")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ") + "-" + uuid4().hex[:8]
    with TemporaryDirectory(dir=root) as staging:
        bundle = Path(staging) / name
        bundle.mkdir(mode=0o700)
        _private_dir(bundle)
        (bundle / "profile.json").write_bytes(raw)
        _copy_database(data_dir / "jobyukti.sqlite3", bundle / "jobyukti.sqlite3")
        return bundle.rename(root / name)


def snapshot(data_dir, root=None):
    initialize_storage(data_dir)
    with file_lock(data_dir / ".profile.lock"):
        profile, _ = read_profile(data_dir)
        return _snapshot(data_dir, encode(profile), root or backup_root(data_dir))


def save_profile(data_dir, profile, expected_revision, root=None):
    raw = encode(profile)
    with file_lock(data_dir / ".profile.lock"):
        current, revision = read_profile(data_dir)
        if expected_revision != revision:
            raise ValueError("This profile changed in another session. Reload before saving.")
        if profile == current:
            return None
        with TemporaryDirectory(dir=data_dir) as staging:
            pending = Path(staging) / "profile.json"
            pending.write_bytes(raw)
            backup = _snapshot(data_dir, raw, root or backup_root(data_dir))
            pending.replace(data_dir / "profile.json")
        return backup


def restore(bundle, destination):
    if destination.exists():
        raise ValueError("Choose a new restore directory.")
    profile, revision = read_profile(bundle)
    if revision is None:
        raise ValueError("Backup is missing profile.json.")
    with TemporaryDirectory(dir=destination.parent) as staging:
        restored = Path(mkdtemp(dir=staging))
        _private_dir(restored)
        _copy_database(bundle / "jobyukti.sqlite3", restored / "jobyukti.sqlite3")
        (restored / "profile.json").write_bytes(encode(profile))
        initialize_storage(restored)
        restored.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("backup")
    recovery = commands.add_parser("restore")
    recovery.add_argument("bundle", type=Path)
    recovery.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.command == "backup":
        print(snapshot(DATA_DIR))
    else:
        restore(args.bundle, args.destination)
