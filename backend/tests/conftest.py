import pytest

from backend.app import paths


@pytest.fixture(autouse=True)
def own_location_file(tmp_path, monkeypatch):
    """Every test saves and reads its choice of data folder in its own temporary folder. The real
    file of a source checkout could name the owner's data folder, and a test must never open it."""
    choice = tmp_path / "location" / "location.json"
    monkeypatch.setattr(paths, "location_file", lambda: choice)
    return choice
