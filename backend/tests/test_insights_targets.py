"""Monthly spending targets: stored per category id and calendar month in the active database, kept
through a rename and a restart, gone with their category, and an unset target distinct from zero."""
from contextlib import closing
import sqlite3

from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.app.paths import DATABASE_NAME
from backend.app.store import Store

TEST_HOSTS = ("testserver",)


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


def new_category(client, name="Weekly shop"):
    """A category the owner creates; the starter categories already hold the obvious names."""
    response = client.post("/api/categories", json={"name": name, "group": "Food"})
    assert response.status_code == 200
    return response.json()["id"]


def targets(client):
    response = client.get("/api/targets")
    assert response.status_code == 200
    return response.json()


def put(client, category_id, month, amount_cents):
    return client.put("/api/targets", json={"category_id": category_id, "month": month, "amount_cents": amount_cents})


def test_a_target_is_set_then_replaced_and_another_month_keeps_its_own(client):
    groceries = new_category(client)
    assert put(client, groceries, "2026-05", 38000).json() == {"category_id": groceries, "month": "2026-05", "amount_cents": 38000}
    assert put(client, groceries, "2026-06", 45000).status_code == 200
    assert put(client, groceries, "2026-05", 50000).status_code == 200
    assert targets(client) == [{"category_id": groceries, "month": "2026-05", "amount_cents": 50000},
                               {"category_id": groceries, "month": "2026-06", "amount_cents": 45000}]


def test_a_target_survives_a_rename_and_a_restart(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as first:
        groceries = new_category(first)
        assert put(first, groceries, "2026-05", 38000).status_code == 200
        assert first.put(f"/api/categories/{groceries}", json={"name": "Food shopping", "group": "Food"}).status_code == 200
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as restarted:
        assert targets(restarted) == [{"category_id": groceries, "month": "2026-05", "amount_cents": 38000}]
        names = {item["id"]: item["name"] for item in restarted.get("/api/categories").json()}
        assert names[groceries] == "Food shopping"


def test_removing_a_target_leaves_none_and_zero_is_a_target_of_its_own(client):
    groceries = new_category(client)
    put(client, groceries, "2026-05", 38000)
    assert client.delete(f"/api/targets/{groceries}/2026-05").status_code == 204
    assert targets(client) == []
    assert put(client, groceries, "2026-05", 0).status_code == 200
    assert targets(client) == [{"category_id": groceries, "month": "2026-05", "amount_cents": 0}]
    # Removing a target that is not set is no error.
    assert client.delete(f"/api/targets/{groceries}/2026-07").status_code == 204


def test_a_deleted_category_takes_its_targets_along(client):
    groceries = new_category(client)
    travel = new_category(client, "Train tickets")
    put(client, groceries, "2026-05", 38000)
    put(client, travel, "2026-05", 20000)
    assert client.delete(f"/api/categories/{groceries}").status_code == 204
    assert targets(client) == [{"category_id": travel, "month": "2026-05", "amount_cents": 20000}]
    response = put(client, groceries, "2026-05", 1000)
    assert response.status_code == 404
    assert response.json()["code"] == "category_not_found"


@pytest.mark.parametrize("month", ["2026-13", "2026-5", "May 2026"])
def test_a_month_that_is_not_a_calendar_month_is_refused(client, month):
    groceries = new_category(client)
    assert put(client, groceries, month, 100).status_code == 422
    assert client.delete(f"/api/targets/{groceries}/{month}").status_code == 422


def test_a_negative_target_is_refused(client):
    assert put(client, new_category(client), "2026-05", -1).status_code == 422


def test_resetting_the_data_removes_every_target(client):
    put(client, new_category(client), "2026-05", 100)
    assert client.delete("/api/data").status_code == 204
    assert targets(client) == []


def test_a_database_from_before_targets_gets_the_table_once(tmp_path):
    path = tmp_path / DATABASE_NAME
    Store(path).close()
    with closing(sqlite3.connect(path)) as db:
        db.execute("DROP TABLE spending_targets")
        db.commit()
    for _ in range(2):  # the step is idempotent: a second start finds the table and keeps it
        store = Store(path)
        category_id = store.list_categories()[0]["id"]
        store.set_target(category_id, "2026-05", 100)
        assert store.list_targets() == [{"category_id": category_id, "month": "2026-05", "amount_cents": 100}]
        store.close()
