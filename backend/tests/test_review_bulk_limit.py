"""A bulk edit reaches every selected booking up to the API's 100,000-id limit."""
from fastapi.testclient import TestClient
import pytest

from backend.app import store as store_module
from backend.app.main import create_app
from backend.tests.bulk_helpers import BEYOND_LIMIT, HOSTS, filled, state


@pytest.fixture(scope="module")
def big(tmp_path_factory):
    store = filled(tmp_path_factory.mktemp("bulk"), BEYOND_LIMIT)
    yield store
    store.close()


@pytest.mark.parametrize("count", [32_765, 32_766, 32_767, BEYOND_LIMIT])
def test_every_edit_kind_reaches_the_whole_selection_around_the_parameter_limit(big, count):
    ids = sorted(state(big))[:count]
    # The last booking is the unselected control; at the full size nothing is left over.
    control = sorted(state(big))[-1] if count < BEYOND_LIMIT else None
    food = next(item["id"] for item in big.list_categories() if item["name"] == "Groceries")
    before = state(big)
    assert big.update_transactions(ids, category_id=food, set_category=True, note="  bulk  ",
                                   add_tags=["Trip", "Old"]) == count
    after = state(big)
    assert all(after[item] == (food, True, "bulk", ("Old", "Trip")) for item in ids)
    assert control is None or after[control] == before[control]
    assert big.update_transactions(ids, remove_tags=["Old"], set_category=True, category_id=None, note="") == count
    cleared = state(big)
    assert all(cleared[item][1:] == (False, "", ("Trip",)) for item in ids)
    assert control is None or cleared[control] == before[control]
    big.update_transactions(ids, remove_tags=["Trip"])


def test_a_failure_partway_through_a_large_bulk_edit_leaves_every_booking_as_it_was(big, monkeypatch):
    ids = sorted(state(big))
    food = next(item["id"] for item in big.list_categories() if item["name"] == "Groceries")
    before = state(big)
    calls = []

    def failing(tags):
        calls.append(tags)
        if len(calls) == 2:  # the remove-tags pass, after category, note and added tags were written
            raise RuntimeError("forced")
        return tags

    monkeypatch.setattr(store_module, "clean_tags", failing)
    with pytest.raises(RuntimeError):
        big.update_transactions(ids, category_id=food, set_category=True, note="x", add_tags=["A"], remove_tags=["B"])
    assert state(big) == before




def test_the_api_accepts_a_selection_beyond_the_parameter_limit(tmp_path):
    store = filled(tmp_path, BEYOND_LIMIT)
    ids = [item["id"] for item in store.list_transactions()]
    store.close()
    with TestClient(create_app(tmp_path, HOSTS)) as client:
        reply = client.patch("/api/transactions", json={"ids": ids, "add_tags": ["Trip"], "note": "bulk"})
        assert reply.status_code == 200, reply.text
        assert reply.json() == {"updated": BEYOND_LIMIT}
        assert all(item["tags"] == ["Trip"] and item["note"] == "bulk" for item in client.get("/api/transactions").json())
