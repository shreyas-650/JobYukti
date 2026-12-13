"""Set up the private workspace used by the local app."""

import logging
import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
logger = logging.getLogger(__name__)


def initialize_storage(data_dir: Path) -> Path:
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in ("resumes", "exports"):
        (data_dir / name).mkdir(mode=0o700, exist_ok=True)

    database = data_dir / "jobyukti.sqlite3"
    if not database.exists():
        # Publish a complete file without replacing one created by another session.
        with TemporaryDirectory(dir=data_dir) as staging:
            new_database = Path(staging) / database.name
            with (
                closing(sqlite3.connect(":memory:")) as empty,
                closing(sqlite3.connect(new_database)) as target,
            ):
                empty.backup(target)
            try:
                os.link(new_database, database)
                logger.info("Initialized the local database")
            except FileExistsError:
                pass

    with database.open("rb") as stored:
        if stored.read(16) != b"SQLite format 3\x00":
            raise sqlite3.DatabaseError("Invalid local database header")
    return database


@contextmanager
def file_lock(path):
    with path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield  # Closing the descriptor releases the operating-system lock.
