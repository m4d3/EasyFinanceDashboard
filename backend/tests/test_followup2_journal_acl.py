"""In a folder the owner chose, the journal SQLite writes beside the database during a save is owner-only too.

Follow-up to the shared-folder permission fix (2026-12-03): only finance.sqlite3 itself was limited, and
SQLite created finance.sqlite3-journal with the folder's inherited ACL for the length of every write, so
any user who could read the folder could read the pages that write was changing. Keeping one limited
journal for good (journal_mode TRUNCATE) held it open and made other writers fail with "disk I/O error",
so the second test pins that another program can still write while the app has the database open.
ACLs are read back with PowerShell's Get-Acl, never with the code under test."""
from contextlib import closing
import os
import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend.app import main, paths
from backend.tests.test_data_folder import TEST_HOSTS
from backend.tests.test_folder_access import allowed_sids, owner_sid
from backend.tests.test_review_folder_permissions import sddl, shared_folder

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows ACLs")


@pytest.fixture
def chosen_store(tmp_path, monkeypatch):
    """The store the app opens on a shared folder the owner chose, and the folder's original ACLs."""
    shared, acls = shared_folder(tmp_path)
    monkeypatch.delenv(paths.ENVIRONMENT_OVERRIDE, raising=False)
    monkeypatch.setattr(main, "data_folder", lambda: tmp_path / "default")
    monkeypatch.setattr(main, "data_location", lambda _default: paths.DataLocation(shared))
    opened = []
    real_store = main.Store

    def capturing_store(path):
        opened.append(real_store(path))
        return opened[-1]

    monkeypatch.setattr(main, "Store", capturing_store)
    with TestClient(main.create_app(allowed_hosts=TEST_HOSTS)) as client:
        assert client.get("/api/info").json()["data_folder"] == str(shared)
        yield opened[0], acls


def test_every_file_sqlite_writes_during_a_save_is_owner_only(chosen_store):
    store, acls = chosen_store
    others = set(acls)
    folder = store.path.parent
    with store.transaction() as db:
        db.execute("INSERT INTO meta (key, value) VALUES ('probe', 'a booking change')")
        during = {path.name: allowed_sids(path) for path in folder.iterdir() if path not in others}
    owner_only = {owner_sid(), paths.SYSTEM_SID, paths.ADMINISTRATORS_SID}
    # The write must have produced its journal, or this probe saw nothing to judge.
    assert f"{paths.DATABASE_NAME}-journal" in during
    assert during == dict.fromkeys(during, owner_only)
    # A write that changes no page never opens the journal it was given.
    with store.transaction() as db:
        db.execute("SELECT COUNT(*) FROM meta")
    # Nothing is left beside the database once the writes are done, and nobody else's file changed.
    assert {path.name for path in folder.iterdir() if path not in others} == {paths.DATABASE_NAME}
    assert {path: sddl(path) for path in acls} == acls


def test_another_program_can_still_write_while_the_app_has_the_database_open(chosen_store):
    store, _acls = chosen_store
    with store.transaction() as db:
        db.execute("INSERT INTO meta (key, value) VALUES ('app', 'first')")
    # A plain SQLite client in the default journal mode deletes the journal when it commits.
    with closing(sqlite3.connect(store.path)) as other, other:
        other.execute("INSERT INTO meta (key, value) VALUES ('other', 'second')")
    with store.transaction() as db:
        db.execute("INSERT INTO meta (key, value) VALUES ('app again', 'third')")
    assert {row["key"] for row in store.query("SELECT key FROM meta")} >= {"app", "other", "app again"}
