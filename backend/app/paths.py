"""Where the app keeps its database.

Portable by default: the packaged exe keeps its data in a folder beside itself,
so copying the exe and that folder moves everything. When that folder cannot
be written (the exe sits in Program Files), it falls back to %LOCALAPPDATA%.
"""
import os
from pathlib import Path
import sys
import tempfile

APP_NAME = "FinanceDashboard"
ENVIRONMENT_OVERRIDE = "FINANCE_DASHBOARD_DATA"


DATABASE_NAME = "finance.sqlite3"


def writable(folder: Path) -> bool:
    """Probe with an anonymous temporary file. A fixed probe name raced: two requests probing
    at once, or a virus scanner holding the fresh file, made the delete fail and sent the app
    to the empty fallback folder (measured 2026-12-02: some starts showed no bookings)."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def data_folder() -> Path:
    override = os.environ.get(ENVIRONMENT_OVERRIDE)
    if override:
        return Path(override)
    if getattr(sys, "frozen", False):
        beside = Path(sys.executable).resolve().parent / f"{APP_NAME}-data"
        # Existing bookings always win: never switch to another folder because a probe failed.
        if (beside / DATABASE_NAME).is_file() or writable(beside):
            return beside
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
    # A source checkout keeps its data inside the repository, ignored by git.
    return Path(__file__).resolve().parents[2] / ".data"
