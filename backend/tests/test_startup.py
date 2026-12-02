"""Startup must open exactly one database, and the packaged app must keep finding its bookings.

Both guard a field failure (2026-12-02): the first page load's parallel requests each picked
a data folder, a racy write probe sent some of them to the empty fallback, and one start
answered from two databases. Category ids then pointed nowhere and a chart crashed."""
from concurrent.futures import ThreadPoolExecutor
import sys
import threading
import time

from fastapi.testclient import TestClient

from backend.app import main, paths

TEST_HOSTS = ("testserver",)


def test_parallel_first_requests_open_one_database(tmp_path, monkeypatch):
    opened = []
    real_store = main.Store

    def slow_store(path):
        opened.append(threading.get_ident())
        time.sleep(0.05)  # widen the window in which a second request could open its own copy
        return real_store(path)

    monkeypatch.setattr(main, "Store", slow_store)
    monkeypatch.setattr(main, "data_folder", lambda: tmp_path)
    with TestClient(main.create_app(allowed_hosts=TEST_HOSTS)) as client:
        with ThreadPoolExecutor(8) as pool:
            answers = list(pool.map(lambda path: client.get(path).status_code,
                                    ["/api/info", "/api/transactions", "/api/categories", "/api/recurring"] * 2))
    assert answers == [200] * 8
    assert len(opened) == 1


def frozen_exe(monkeypatch, folder):
    monkeypatch.delenv(paths.ENVIRONMENT_OVERRIDE, raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(folder / "FinanceDashboard.exe"))
    monkeypatch.setenv("LOCALAPPDATA", str(folder / "local"))


def failing_probe(*_args, **_kwargs):
    raise PermissionError("file in use by another process")


def test_existing_bookings_beside_the_exe_win_even_when_the_probe_fails(tmp_path, monkeypatch):
    frozen_exe(monkeypatch, tmp_path)
    beside = tmp_path / "FinanceDashboard-data"
    beside.mkdir()
    (beside / paths.DATABASE_NAME).write_bytes(b"")
    monkeypatch.setattr(paths.tempfile, "TemporaryFile", failing_probe)
    assert paths.data_folder() == beside


def test_unwritable_new_folder_falls_back_to_local_app_data(tmp_path, monkeypatch):
    frozen_exe(monkeypatch, tmp_path)
    monkeypatch.setattr(paths.tempfile, "TemporaryFile", failing_probe)
    assert paths.data_folder() == tmp_path / "local" / "FinanceDashboard"


def test_probe_leaves_nothing_behind(tmp_path):
    assert paths.writable(tmp_path / "data")
    assert list((tmp_path / "data").iterdir()) == []
