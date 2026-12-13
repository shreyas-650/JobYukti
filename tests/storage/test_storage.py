import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from jobyukti import storage

def test_storage_survives_concurrent_startup(tmp_path):
    with ThreadPoolExecutor(max_workers=4) as workers:
        paths = list(workers.map(storage.initialize_storage, [tmp_path] * 4))
    assert len(set(paths)) == 1
    assert (tmp_path / "resumes").is_dir()
    assert (tmp_path / "exports").is_dir()
    with (
        closing(sqlite3.connect(paths[0])) as database,
        closing(sqlite3.connect(tmp_path / "restored.sqlite3")) as restored,
    ):
        database.backup(restored)
        assert (tmp_path / "restored.sqlite3").read_bytes() == paths[0].read_bytes()


def test_existing_invalid_file_is_preserved(tmp_path):
    database = tmp_path / "jobyukti.sqlite3"
    database.write_bytes(b"existing file")
    with pytest.raises(sqlite3.DatabaseError):
        storage.initialize_storage(tmp_path)
    assert database.read_bytes() == b"existing file"

