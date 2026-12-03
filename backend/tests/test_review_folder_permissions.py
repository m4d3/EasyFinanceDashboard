"""A folder the owner chooses in Settings keeps its own permissions and those of every other file in it.

Review finding 1 (2026-12-03): the Settings route limited the chosen folder itself, with a protected,
inheritable ACL, so Windows took other users' access away from every unrelated file already in it.
Only the app's own folder may be limited as a whole; in any other folder only the database's files
are. ACLs are read back with PowerShell's Get-Acl, never with the code under test, and every folder
is a temporary one opened to the built-in Users group first, as a shared folder would be."""
import os
import subprocess

import pytest

from backend.app import main, paths
from backend.app.store import Store
from backend.tests.test_data_folder import import_bookings, started
from backend.tests.test_folder_access import allowed_sids, open_to_users, owner_sid

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows ACLs")


@pytest.fixture
def default_folder(tmp_path, monkeypatch):
    """The app's own folder, as test_data_folder sets it up."""
    folder = tmp_path / "default"
    monkeypatch.delenv(paths.ENVIRONMENT_OVERRIDE, raising=False)
    monkeypatch.setattr(main, "data_folder", lambda: folder)
    return folder


def sddl(path) -> str:
    """The whole security descriptor, so any change to who may do what shows, not only who is named."""
    env = {name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"}
    listed = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                             "(Get-Acl -LiteralPath $env:ACL_PATH).Sddl"],
                            capture_output=True, text=True, env={**env, "ACL_PATH": str(path)})
    assert listed.returncode == 0, f"Get-Acl failed: {listed.stderr.strip()}"
    return listed.stdout.strip()


def shared_folder(tmp_path):
    """A folder other users of the PC may read, with someone else's file in it."""
    shared = tmp_path / "shared"
    shared.mkdir()
    open_to_users(shared)
    sibling = shared / "holiday photos.txt"
    sibling.write_text("synthetic")
    return shared, {path: sddl(path) for path in (shared, sibling)}


def assert_unchanged(acls: dict) -> None:
    assert {path: sddl(path) for path in acls} == acls


def assert_database_private(database) -> None:
    assert allowed_sids(database) == {owner_sid(), paths.SYSTEM_SID, paths.ADMINISTRATORS_SID}


def can_import(client, marker: str) -> bool:
    return client.post("/api/categories", json={"name": marker, "group": "Other", "color": "#123456",
                                                 "excluded": False}).status_code == 200 \
        and import_bookings(client) > 0


def test_moving_into_a_shared_folder_changes_no_other_acl(tmp_path, default_folder):
    shared, acls = shared_folder(tmp_path)
    with started() as client:
        import_bookings(client)
        refused = client.put("/api/data/folder", json={"folder": str(shared), "mode": "use"})
        assert refused.status_code == 422
        assert_unchanged(acls)
        moved = client.put("/api/data/folder", json={"folder": str(shared)})
        assert moved.status_code == 200, moved.text
        assert_unchanged(acls)
        assert can_import(client, "After the move")
    assert_database_private(shared / paths.DATABASE_NAME)
    # The restart opens the saved folder and must leave it as it is too.
    with started() as client:
        assert client.get("/api/info").json()["data_folder"] == str(shared)
        assert can_import(client, "After the restart")
    assert_unchanged(acls)
    assert_database_private(shared / paths.DATABASE_NAME)


def test_using_a_database_in_a_shared_folder_changes_no_other_acl(tmp_path, default_folder):
    shared, acls = shared_folder(tmp_path)
    Store(shared / paths.DATABASE_NAME).close()
    acls = {**acls, shared / paths.DATABASE_NAME: sddl(shared / paths.DATABASE_NAME)}
    with started() as client:
        import_bookings(client)
        refused = client.put("/api/data/folder", json={"folder": str(shared)})
        assert refused.status_code == 409
        assert_unchanged(acls)
        used = client.put("/api/data/folder", json={"folder": str(shared), "mode": "use"})
        assert used.status_code == 200, used.text
        del acls[shared / paths.DATABASE_NAME]
        assert_unchanged(acls)
        assert can_import(client, "After the switch")
    with started() as client:
        assert client.get("/api/info").json()["data_folder"] == str(shared)
        assert can_import(client, "After the restart")
    assert_unchanged(acls)
    assert_database_private(shared / paths.DATABASE_NAME)


def test_the_app_folder_keeps_every_database_file_private(tmp_path, default_folder):
    open_to_users(tmp_path)  # the app's own folder inherits this, as one beside the exe does
    with started() as client:
        assert can_import(client, "In the app folder")
    owner_only = {owner_sid(), paths.SYSTEM_SID, paths.ADMINISTRATORS_SID}
    assert allowed_sids(default_folder) == owner_only
    files = list(default_folder.iterdir())
    assert default_folder / paths.DATABASE_NAME in files
    for file in files:
        assert allowed_sids(file) == owner_only, file.name
