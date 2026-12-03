"""A database created on the first start in a folder the owner chose carries the owner-only ACL from creation.

Follow-up to review of the data-folder setting (2026-12-03): main.py limited folder/finance.sqlite3
before Store created it, keep_database_private logged WinError 2, and the new file kept the folder's
inherited ACL (open to other users in a shared folder) until the next start. The startup opens a
folder other than the app's own only when the saved one still holds its database, so the test makes
data_location name a shared folder whose database is not there (the reviewer's trace). ACLs are read
back with PowerShell's Get-Acl, never with the code under test."""
import os

import pytest
from fastapi.testclient import TestClient

from backend.app import main, paths
from backend.tests.test_data_folder import TEST_HOSTS
from backend.tests.test_folder_access import allowed_sids, owner_sid
from backend.tests.test_review_folder_permissions import sddl, shared_folder

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows ACLs")


def test_a_new_database_is_private_when_the_store_first_opens_it(tmp_path, monkeypatch):
    shared, acls = shared_folder(tmp_path)
    monkeypatch.delenv(paths.ENVIRONMENT_OVERRIDE, raising=False)
    monkeypatch.setattr(main, "data_folder", lambda: tmp_path / "default")
    monkeypatch.setattr(main, "data_location", lambda _default: paths.DataLocation(shared))
    seen = {}
    real_store = main.Store

    def watching_store(path):
        # Before the store writes a byte: who may open the file that is already there?
        seen["existed"] = path.exists()
        seen["allowed"] = allowed_sids(path) if path.exists() else None
        return real_store(path)

    monkeypatch.setattr(main, "Store", watching_store)
    with TestClient(main.create_app(allowed_hosts=TEST_HOSTS)) as client:
        assert client.get("/api/info").json()["data_folder"] == str(shared)
    assert seen["existed"], "the database must exist, limited, before the store opens it"
    owner_only = {owner_sid(), paths.SYSTEM_SID, paths.ADMINISTRATORS_SID}
    assert seen["allowed"] == owner_only
    assert allowed_sids(shared / paths.DATABASE_NAME) == owner_only
    # The folder and the other person's file are untouched.
    assert {path: sddl(path) for path in acls} == acls
