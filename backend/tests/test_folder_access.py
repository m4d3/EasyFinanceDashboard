"""Only the owner's Windows account (plus SYSTEM and Administrators) may open the data folder.

A folder beside the exe or in the source checkout inherits an ACL that usually lets every user of
the PC read it, and with it the database. The ACL is read back with PowerShell, not with the code
under test, and the folder is first opened to the built-in Users group so the fix has work to do."""
import csv
import io
import logging
import os
import subprocess

from fastapi.testclient import TestClient
import pytest

from backend.app import main, paths

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows ACLs")

USERS_SID = "S-1-5-32-545"


def owner_sid() -> str:
    line = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, check=True).stdout
    return next(csv.reader(io.StringIO(line)))[1]


def allowed_sids(path) -> set[str]:
    script = ("(Get-Acl -LiteralPath $env:ACL_PATH).GetAccessRules($true, $true, "
              "[System.Security.Principal.SecurityIdentifier]) | "
              "Where-Object AccessControlType -eq 'Allow' | ForEach-Object { $_.IdentityReference.Value }")
    # A parent PowerShell 7 (GitHub's Windows runner runs every step in pwsh) leaves its own module
    # folders in PSModulePath; Windows PowerShell 5.1 then loads PS7's Security module and Get-Acl fails.
    env = {name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"}
    listed = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, text=True, env={**env, "ACL_PATH": str(path)})
    assert listed.returncode == 0, f"Get-Acl failed: {listed.stderr.strip()}"
    return set(listed.stdout.split())


def open_to_users(folder):
    subprocess.run(["icacls", str(folder), "/grant", f"*{USERS_SID}:(OI)(CI)R"], capture_output=True, check=True)
    assert USERS_SID in allowed_sids(folder)


def test_an_open_folder_and_its_files_are_limited_to_the_owner(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    open_to_users(folder)
    database = folder / paths.DATABASE_NAME
    database.write_bytes(b"")
    assert USERS_SID in allowed_sids(database)
    paths.keep_private(folder)
    expected = {owner_sid(), paths.SYSTEM_SID, paths.ADMINISTRATORS_SID}
    assert allowed_sids(folder) == expected
    assert allowed_sids(database) == expected
    # The owner keeps full use of the folder.
    (folder / "new.txt").write_text("synthetic")
    assert (folder / "new.txt").read_text() == "synthetic"


def test_the_app_limits_the_data_folder_it_creates(tmp_path, monkeypatch):
    open_to_users(tmp_path)  # a new folder inherits this, as one beside the exe inherits its parent's ACL
    folder = tmp_path / "FinanceDashboard-data"
    monkeypatch.setattr(main, "data_folder", lambda: folder)
    with TestClient(main.create_app(allowed_hosts=("testserver",))) as client:
        assert client.get("/api/info").status_code == 200
    assert allowed_sids(folder) == {owner_sid(), paths.SYSTEM_SID, paths.ADMINISTRATORS_SID}


def test_a_folder_without_acls_only_logs_a_warning(tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger=paths.__name__):
        paths.keep_private(tmp_path / "missing")  # stands in for a drive that refuses ACLs
    assert "Could not limit" in caplog.text
