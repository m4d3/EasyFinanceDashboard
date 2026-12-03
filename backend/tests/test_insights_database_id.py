"""A database carries an id of its own, so what the UI remembers per database (saved views) survives a move.

The id lives in the database's meta table and travels on /api/info; the folder and file name do not name the
database any more, because Settings can move the file."""
from contextlib import closing
import re
import sqlite3

import pytest

from backend.app import main, paths
from backend.app.store import Store
from backend.tests.test_data_folder import import_bookings, started


@pytest.fixture
def default_folder(tmp_path, monkeypatch):
    folder = tmp_path / "default"
    monkeypatch.delenv(paths.ENVIRONMENT_OVERRIDE, raising=False)
    monkeypatch.setattr(main, "data_folder", lambda: folder)
    return folder


def info_id(client) -> str:
    return client.get("/api/info").json()["database_id"]


def test_a_new_database_has_an_id_that_a_restart_keeps(default_folder):
    with started() as client:
        first = info_id(client)
    assert re.fullmatch(r"[0-9a-f]{32}", first)
    with started() as client:
        assert info_id(client) == first


def test_moving_the_database_keeps_its_id_while_its_path_changes(tmp_path, default_folder):
    target = tmp_path / "chosen"
    with started() as client:
        import_bookings(client)
        before = client.get("/api/info").json()
        assert client.put("/api/data/folder", json={"folder": str(target)}).status_code == 200
        after = client.get("/api/info").json()
    assert after["database_file"] != before["database_file"], "the move changed the path the old key was built from"
    assert after["database_id"] == before["database_id"]
    with started() as client:  # and a restart on the moved file
        assert info_id(client) == before["database_id"]


def test_another_database_has_another_id(tmp_path, default_folder):
    other = tmp_path / "other"
    other.mkdir()
    Store(other / paths.DATABASE_NAME).close()
    with started() as client:
        mine = info_id(client)
        used = client.put("/api/data/folder", json={"folder": str(other), "mode": "use"})
        assert used.status_code == 200, used.text
        assert info_id(client) != mine


def test_deleting_all_data_keeps_the_id_of_the_file(default_folder):
    with started() as client:
        before = info_id(client)
        import_bookings(client)
        assert client.delete("/api/data").status_code in (200, 204)
        assert client.get("/api/info").json()["transactions"] == 0
        assert info_id(client) == before


def test_a_database_made_before_the_id_existed_gets_one_once(tmp_path):
    path = tmp_path / paths.DATABASE_NAME
    Store(path).close()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM meta WHERE key = 'database_id'")
    older = Store(path)
    adopted = older.database_id()
    older.close()
    assert re.fullmatch(r"[0-9a-f]{32}", adopted)
    again = Store(path)
    assert again.database_id() == adopted
    again.close()
