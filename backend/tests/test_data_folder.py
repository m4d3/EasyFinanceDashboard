"""The owner chooses the data folder in Settings: the database moves there, or the app opens the one there.

Every test runs a fresh app whose default folder is a temporary one; conftest.py keeps the saved
choice in the test's own folder too. A "restart" is a second create_app reading that choice."""
import base64
from contextlib import closing
from datetime import date
import sqlite3
import sys
import threading
import time

from fastapi.testclient import TestClient
import pytest

from backend.app import main, paths
from backend.app.store import Store
from backend.tests.sample_export import export

TEST_HOSTS = ("testserver",)


@pytest.fixture
def default_folder(tmp_path, monkeypatch):
    folder = tmp_path / "default"
    monkeypatch.delenv(paths.ENVIRONMENT_OVERRIDE, raising=False)
    monkeypatch.setattr(main, "data_folder", lambda: folder)
    return folder


def started():
    return TestClient(main.create_app(allowed_hosts=TEST_HOSTS))


def import_bookings(client) -> int:
    content = base64.b64encode(export(end=date(2024, 3, 31))).decode()
    response = client.post("/api/imports", json={"file_name": "Umsaetze.csv", "content_base64": content})
    assert response.status_code == 200
    return len(client.get("/api/transactions").json())


def booking_count(database) -> int:
    with closing(sqlite3.connect(database)) as db:
        return db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]


def test_moving_takes_the_bookings_along_and_survives_a_restart(tmp_path, default_folder):
    target = tmp_path / "chosen" / "nested"
    with started() as client:
        count = import_bookings(client)
        moved = client.put("/api/data/folder", json={"folder": str(target)})
        assert moved.status_code == 200, moved.text
        assert moved.json()["data_folder"] == str(target)
        assert moved.json()["database_file"] == str(target / paths.DATABASE_NAME)
        assert len(client.get("/api/transactions").json()) == count
        # The running app writes to the new file from now on.
        assert client.post("/api/categories", json={"name": "After the move", "group": "Other",
                                                     "color": "#123456", "excluded": False}).status_code == 200
    assert not (default_folder / paths.DATABASE_NAME).exists()
    assert booking_count(target / paths.DATABASE_NAME) == count
    with started() as client:
        info = client.get("/api/info").json()
        assert info["data_folder"] == str(target)
        assert info["transactions"] == count
        assert "After the move" in {item["name"] for item in client.get("/api/categories").json()}


def test_a_folder_that_already_holds_a_database_is_never_overwritten(tmp_path, default_folder):
    other = tmp_path / "other"
    other.mkdir()
    Store(other / paths.DATABASE_NAME).close()  # an empty database with no bookings
    with started() as client:
        count = import_bookings(client)
        refused = client.put("/api/data/folder", json={"folder": str(other)})
        assert refused.status_code == 409
        assert "already holds a database" in refused.json()["detail"]
        assert booking_count(other / paths.DATABASE_NAME) == 0
        assert client.get("/api/info").json()["transactions"] == count

        used = client.put("/api/data/folder", json={"folder": str(other), "mode": "use"})
        assert used.status_code == 200, used.text
        assert used.json()["database_file"] == str(other / paths.DATABASE_NAME)
        assert client.get("/api/transactions").json() == []
    # Using another database leaves the current one where it is.
    assert booking_count(default_folder / paths.DATABASE_NAME) == count


def test_using_a_folder_without_a_database_is_refused(tmp_path, default_folder):
    with started() as client:
        refused = client.put("/api/data/folder", json={"folder": str(tmp_path / "empty"), "mode": "use"})
        assert refused.status_code == 422
        assert client.get("/api/info").json()["data_folder"] == str(default_folder)


def test_a_failure_before_the_switch_keeps_the_old_database(tmp_path, default_folder, monkeypatch):
    target = tmp_path / "chosen"
    with started() as client:
        count = import_bookings(client)
        with monkeypatch.context() as unwritable:
            unwritable.setattr(paths, "writable", lambda folder: False)
            refused = client.put("/api/data/folder", json={"folder": str(target)})
        assert refused.status_code == 422
        assert "cannot create or write" in refused.json()["detail"]
        assert client.get("/api/info").json()["data_folder"] == str(default_folder)
    assert not (target / paths.DATABASE_NAME).exists()
    assert booking_count(default_folder / paths.DATABASE_NAME) == count


def test_a_choice_that_cannot_be_saved_leaves_no_copy_and_keeps_the_old_database(tmp_path, default_folder,
                                                                                  monkeypatch):
    target = tmp_path / "chosen"

    def unsaved(_folder):
        raise PermissionError("location file is read-only")

    with started() as client:
        count = import_bookings(client)
        monkeypatch.setattr(main, "save_folder", unsaved)
        refused = client.put("/api/data/folder", json={"folder": str(target)})
        assert refused.status_code == 422
        assert str(default_folder / paths.DATABASE_NAME) in refused.json()["detail"]
        assert client.get("/api/info").json()["data_folder"] == str(default_folder)
        # The old database still takes writes.
        assert client.post("/api/categories", json={"name": "Still here", "group": "Other",
                                                     "color": "#123456", "excluded": False}).status_code == 200
    assert not (target / paths.DATABASE_NAME).exists()
    assert booking_count(default_folder / paths.DATABASE_NAME) == count
    assert paths.saved_folder() is None


def test_a_write_during_the_move_lands_in_the_new_database(tmp_path, default_folder, monkeypatch):
    target = tmp_path / "chosen"
    copied = threading.Event()
    real_use = Store.use

    def slow_use(self, path, keep):
        copied.set()
        time.sleep(0.3)  # the copy is made; a write that does not wait would land in the old file only
        real_use(self, path, keep)

    monkeypatch.setattr(Store, "use", slow_use)
    with started() as client:
        client.get("/api/info")
        mover = threading.Thread(target=client.put, args=("/api/data/folder",), kwargs={"json": {"folder": str(target)}})
        mover.start()
        assert copied.wait(5)
        written = client.post("/api/categories", json={"name": "Written meanwhile", "group": "Other",
                                                        "color": "#123456", "excluded": False})
        mover.join()
        assert written.status_code == 200
        assert client.get("/api/info").json()["data_folder"] == str(target)
        assert "Written meanwhile" in {item["name"] for item in client.get("/api/categories").json()}


def test_the_environment_variable_beats_the_settings(tmp_path, monkeypatch):
    fixed = tmp_path / "fixed"
    monkeypatch.setenv(paths.ENVIRONMENT_OVERRIDE, str(fixed))
    paths.save_folder(tmp_path / "saved")
    with started() as client:
        info = client.get("/api/info").json()
        assert info["data_folder"] == str(fixed)
        assert info["data_folder_fixed"] is True
        refused = client.put("/api/data/folder", json={"folder": str(tmp_path / "chosen")})
        assert refused.status_code == 409
        assert paths.ENVIRONMENT_OVERRIDE in refused.json()["detail"]
    assert not (tmp_path / "chosen").exists()
    assert paths.saved_folder() == tmp_path / "saved"


def test_a_missing_saved_folder_starts_on_the_default_and_says_so(tmp_path, default_folder):
    gone = tmp_path / "unplugged drive"
    paths.save_folder(gone)
    with started() as client:
        info = client.get("/api/info").json()
        assert info["data_folder"] == str(default_folder)
        assert str(gone) in info["data_folder_problem"]
        assert "restart" in info["data_folder_problem"]
    assert not gone.exists()
    # The choice is kept, so the bookings come back once the drive is connected again.
    assert paths.saved_folder() == gone


def test_relative_and_program_folders_are_refused(tmp_path, default_folder, monkeypatch):
    unpacked = tmp_path / "_MEI1234"
    unpacked.mkdir()
    monkeypatch.setattr(sys, "_MEIPASS", str(unpacked), raising=False)
    with started() as client:
        relative = client.put("/api/data/folder", json={"folder": "Finance"})
        assert relative.status_code == 422
        assert "full path" in relative.json()["detail"]
        inside = client.put("/api/data/folder", json={"folder": str(unpacked / "data")})
        assert inside.status_code == 422
        assert "deleted when it closes" in inside.json()["detail"]
        same = client.put("/api/data/folder", json={"folder": str(default_folder)})
        assert same.status_code == 422
    assert not (unpacked / "data").exists()
