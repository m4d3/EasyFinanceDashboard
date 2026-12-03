"""A bulk edit reports the distinct bookings it reached and refuses a stale selection."""
from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.app.store import NotFound
from backend.tests.bulk_helpers import HOSTS, filled, state


def test_a_missing_booking_alone_is_a_stale_selection_not_one_success(tmp_path):
    store = filled(tmp_path, 3)
    before = state(store)
    with pytest.raises(NotFound):
        store.update_transactions([999_999], note="x", add_tags=["A"])
    assert state(store) == before
    store.close()


def test_the_count_is_the_distinct_existing_bookings_and_the_edit_applies_once(tmp_path):
    store = filled(tmp_path, 3)
    first, second, third = sorted(state(store))
    assert store.update_transactions([first, first, 999_999], add_tags=["A"], note="n") == 1
    after = state(store)
    assert after[first][2:] == ("n", ("A",))
    assert after[second][2:] == after[third][2:] == ("", ())
    store.close()


def test_the_api_reports_distinct_bookings_and_answers_404_for_missing_only(tmp_path):
    store = filled(tmp_path, 2)
    first = sorted(state(store))[0]
    store.close()
    with TestClient(create_app(tmp_path, HOSTS)) as client:
        mixed = client.patch("/api/transactions", json={"ids": [first, first, 999_999], "note": "n"})
        assert mixed.json() == {"updated": 1}
        missing = client.patch("/api/transactions", json={"ids": [999_999], "note": "n"})
        assert missing.status_code == 404
        assert "Reload" in missing.json()["detail"]


def test_the_api_maximum_of_100000_ids_reports_only_the_bookings_that_exist(tmp_path):
    store = filled(tmp_path, 3)
    real = sorted(state(store))
    store.close()
    ids = real + list(range(1_000_000, 1_000_000 + 100_000 - len(real)))
    assert len(ids) == 100_000
    with TestClient(create_app(tmp_path, HOSTS)) as client:
        assert client.patch("/api/transactions", json={"ids": ids, "note": "n"}).json() == {"updated": 3}


def test_a_selection_whose_import_was_deleted_is_stale(tmp_path):
    store = filled(tmp_path, 2)
    ids = list(state(store))
    store.delete_import(store.query("SELECT id FROM imports")[0][0])
    with pytest.raises(NotFound):
        store.update_transactions(ids, note="x")
    store.close()
