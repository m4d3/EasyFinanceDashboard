"""Settings opens only this app's database, of any version; any other SQLite file stays as it is.

Review finding 5 (2026-12-03): "use the database in that folder" built a Store on whatever file was
named finance.sqlite3, and building one creates the dashboard's tables. An unrelated SQLite file
became the active database and gained them. A fresh database still starts on the normal startup path."""
from contextlib import closing
import sqlite3

from fastapi.testclient import TestClient
import pytest

from backend.app import main, paths
from backend.app.store import Store

# The schema of the first release (commit 5bc22a8): no accounts table, no category roles, and
# recurring statuses without their bookings. Every later change is one of Store._migrate's steps.
FIRST_RELEASE_SCHEMA = """
CREATE TABLE imports (
  id INTEGER PRIMARY KEY, file_name TEXT NOT NULL, imported_at TEXT NOT NULL, format TEXT NOT NULL,
  rows_total INTEGER NOT NULL, rows_new INTEGER NOT NULL, first_date TEXT, last_date TEXT);
CREATE TABLE categories (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, grp TEXT NOT NULL DEFAULT 'Other',
  color TEXT NOT NULL DEFAULT '#8a8f98', excluded INTEGER NOT NULL DEFAULT 0);
CREATE TABLE transactions (
  id INTEGER PRIMARY KEY, fingerprint TEXT NOT NULL UNIQUE,
  import_id INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE,
  account_iban TEXT NOT NULL, account_name TEXT NOT NULL, booking_date TEXT NOT NULL, value_date TEXT NOT NULL,
  counterparty TEXT NOT NULL, counterparty_iban TEXT NOT NULL, counterparty_bic TEXT NOT NULL,
  booking_text TEXT NOT NULL, purpose TEXT NOT NULL, amount_cents INTEGER NOT NULL, currency TEXT NOT NULL,
  balance_cents INTEGER, bank_note TEXT NOT NULL, creditor_id TEXT NOT NULL, mandate_ref TEXT NOT NULL,
  category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
  category_manual INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '');
CREATE TABLE transaction_tags (
  transaction_id INTEGER NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  tag TEXT NOT NULL, manual INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (transaction_id, tag));
CREATE TABLE rules (
  id INTEGER PRIMARY KEY, pattern TEXT NOT NULL, field TEXT NOT NULL DEFAULT 'any',
  match_type TEXT NOT NULL DEFAULT 'contains', direction TEXT NOT NULL DEFAULT 'any',
  category_id INTEGER REFERENCES categories(id) ON DELETE CASCADE, tags TEXT NOT NULL DEFAULT '[]',
  position INTEGER NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 1);
CREATE TABLE recurring_status (key TEXT PRIMARY KEY, status TEXT NOT NULL);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO categories (name, grp) VALUES ('Legacy groceries', 'Living');
INSERT INTO recurring_status (key, status) VALUES ('legacy series', 'confirmed');
INSERT INTO meta (key, value) VALUES ('seeded', '1');
"""


@pytest.fixture
def default_folder(tmp_path, monkeypatch):
    folder = tmp_path / "default"
    monkeypatch.delenv(paths.ENVIRONMENT_OVERRIDE, raising=False)
    monkeypatch.setattr(main, "data_folder", lambda: folder)
    return folder


def started():
    return TestClient(main.create_app(allowed_hosts=("testserver",)))


def written(folder, script: str):
    folder.mkdir()
    with closing(sqlite3.connect(folder / paths.DATABASE_NAME)) as db:
        db.executescript(script)
    return folder / paths.DATABASE_NAME


def schema(database) -> list:
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as db:
        return db.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall()


def columns(database, table: str) -> set[str]:
    with closing(sqlite3.connect(database)) as db:
        return {row[1] for row in db.execute(f"PRAGMA table_info({table})")}


def can_write(client, name: str) -> bool:
    return client.post("/api/categories", json={"name": name, "group": "Other", "color": "#123456",
                                                 "excluded": False}).status_code == 200


def test_an_unrelated_database_is_refused_and_left_as_it_is(tmp_path, default_folder):
    unrelated = written(tmp_path / "photos", "CREATE TABLE photos (id INTEGER PRIMARY KEY, name TEXT);"
                                             "INSERT INTO photos (name) VALUES ('beach.jpg');")
    before, tables = unrelated.read_bytes(), schema(unrelated)
    with started() as client:
        active = client.get("/api/info").json()["database_file"]
        refused = client.put("/api/data/folder", json={"folder": str(unrelated.parent), "mode": "use"})
        assert refused.status_code == 422
        detail = refused.json()["detail"]
        assert "not a Finance Dashboard database" in detail and "Choose" in detail
        assert client.get("/api/info").json()["database_file"] == active
        assert can_write(client, "Still on the old database")
    assert unrelated.read_bytes() == before
    assert schema(unrelated) == tables
    assert paths.saved_folder() is None
    assert sorted(path.name for path in unrelated.parent.iterdir()) == [paths.DATABASE_NAME]


def test_a_current_database_opens(tmp_path, default_folder):
    (tmp_path / "current").mkdir()
    Store(tmp_path / "current" / paths.DATABASE_NAME).close()
    with started() as client:
        used = client.put("/api/data/folder", json={"folder": str(tmp_path / "current"), "mode": "use"})
        assert used.status_code == 200, used.text
        assert can_write(client, "On the current database")


def test_a_first_release_database_opens_and_is_brought_up_to_date(tmp_path, default_folder):
    legacy = written(tmp_path / "legacy", FIRST_RELEASE_SCHEMA)
    with started() as client:
        used = client.put("/api/data/folder", json={"folder": str(legacy.parent), "mode": "use"})
        assert used.status_code == 200, used.text
        assert "Legacy groceries" in {item["name"] for item in client.get("/api/categories").json()}
        assert can_write(client, "On the legacy database")
    assert "role" in columns(legacy, "categories")
    assert "fingerprints" in columns(legacy, "recurring_status")
    assert columns(legacy, "accounts")
