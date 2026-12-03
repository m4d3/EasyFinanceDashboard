"""Move and Use work on a database named by a UNC path (\\\\server\\share\\...), as on a network share.

Follow-up to review of the data-folder setting (2026-12-03): check_dashboard opened the file through
Path.as_uri(), which writes a UNC path as file://server/share/..., and SQLite rejects the authority
("invalid uri authority"), so every database on a share was refused. The test reaches the temporary
folder through the machine's own administrative share (\\\\127.0.0.1\\C$) and is skipped, with the
reason, where that share is not reachable."""
import os
from pathlib import Path

import pytest

from backend.app.store import NotADashboard, Store, check_dashboard


def share_path(local: Path) -> Path:
    """The same file through \\\\127.0.0.1\\<drive>$, or a skip when this machine does not offer that share."""
    if os.name != "nt":
        pytest.skip("UNC paths exist on Windows only")
    resolved = local.resolve()
    unc = Path("\\\\127.0.0.1\\" + resolved.drive[0] + "$" + str(resolved)[2:])
    if not unc.exists():
        pytest.skip(f"the administrative share {unc.anchor} is not reachable on this machine")
    return unc


@pytest.fixture
def shared_database(tmp_path):
    # A folder name with '#', '%' and a space also proves the URI is escaped, not only prefixed.
    folder = tmp_path / "a#b %41"
    Store(folder / "finance.sqlite3").close()
    return share_path(folder / "finance.sqlite3")


def test_check_dashboard_reads_a_database_on_a_share(shared_database):
    check_dashboard(shared_database)


def test_check_dashboard_still_refuses_another_file_on_a_share(tmp_path):
    import sqlite3
    other = tmp_path / "other.sqlite3"
    with sqlite3.connect(other) as db:
        db.execute("CREATE TABLE notes (text TEXT)")
    with pytest.raises(NotADashboard):
        check_dashboard(share_path(other))


def test_move_to_a_new_database_on_a_share(tmp_path):
    current = Store(tmp_path / "current" / "finance.sqlite3")
    target_folder = tmp_path / "target"
    target_folder.mkdir()
    target = share_path(target_folder) / "finance.sqlite3"
    try:
        current.move_to(target, keep=lambda: None)
        assert current.path == target and (target_folder / "finance.sqlite3").is_file()
    finally:
        current.close()


def test_use_continues_on_a_database_on_a_share(shared_database, tmp_path):
    current = Store(tmp_path / "current" / "finance.sqlite3")
    try:
        current.use(shared_database, keep=lambda: None)
        assert current.path == shared_database
    finally:
        current.close()
