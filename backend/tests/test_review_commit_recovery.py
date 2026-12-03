"""A write that fails, at COMMIT or in its own body, leaves the store ready for the next write.

Review finding 4 (2026-12-03): another program reading the database made a COMMIT time out, and the
store's one shared connection kept that transaction open; every later write then failed with
"cannot start a transaction within a transaction" until the app restarted."""
from contextlib import closing
import sqlite3

import pytest

from backend.app.paths import DATABASE_NAME
from backend.app.store import Store


def markers(database) -> list[str]:
    with closing(sqlite3.connect(database)) as db:
        return [value for (value,) in db.execute("SELECT value FROM meta WHERE key LIKE 'marker%' ORDER BY key")]


def write_marker(store: Store, key: str, value: str) -> None:
    with store.transaction() as db:
        db.execute("INSERT INTO meta (key, value) VALUES (?, ?)", (key, value))


@pytest.fixture
def store(tmp_path):
    store = Store(tmp_path / DATABASE_NAME)
    yield store
    store.close()


def test_a_commit_that_times_out_leaves_the_store_usable(store):
    store.query("PRAGMA busy_timeout = 100")  # milliseconds; the default 5 s only slows the test
    reader = sqlite3.connect(store.path, isolation_level=None)
    try:
        reader.execute("BEGIN")
        reader.execute("SELECT COUNT(*) FROM meta").fetchone()  # holds its read lock until COMMIT
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            write_marker(store, "marker 1", "lost to the reader")
        reader.execute("COMMIT")
    finally:
        reader.close()
    write_marker(store, "marker 2", "written after the reader left")
    store.close()
    assert markers(store.path) == ["written after the reader left"]


def test_an_error_in_the_body_rolls_back_and_reaches_the_caller(store):
    with pytest.raises(ValueError, match="body failed"):
        with store.transaction() as db:
            db.execute("INSERT INTO meta (key, value) VALUES ('marker 1', 'rolled back')")
            raise ValueError("body failed")
    # A body whose transaction SQLite already ended (as some errors do) keeps its own error too.
    with pytest.raises(ValueError, match="after its end"):
        with store.transaction() as db:
            db.execute("INSERT INTO meta (key, value) VALUES ('marker 2', 'rolled back too')")
            db.execute("ROLLBACK")
            raise ValueError("body failed after its end")
    write_marker(store, "marker 3", "written afterwards")
    store.close()
    assert markers(store.path) == ["written afterwards"]
