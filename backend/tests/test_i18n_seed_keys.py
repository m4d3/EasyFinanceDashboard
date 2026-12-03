"""Starter categories carry a stable seed_key (and their group a group_key) so the UI can show them in
the owner's language while the stored name still reads as the starter text.

fixtures/pre_seed_keys.sql is a database written by the code before the column existed
(fixtures/build_pre_seed_keys.py builds it): Salary untouched, Groceries renamed "Lebensmittel",
Utilities moved to the group "Home", Shopping renamed "Spending", and an own category "Trips"."""
from contextlib import closing
from pathlib import Path
import re
import sqlite3

from fastapi.testclient import TestClient
import pytest

from backend.app import defaults
from backend.app.main import create_app
from backend.app.paths import DATABASE_NAME
from backend.app.store import Store
from backend.tests.test_api import TEST_HOSTS
from backend.tests.test_review_currency_identity import restore

FIXTURES = Path(__file__).parent / "fixtures"
OWN = {"group": "Other", "color": "#123456", "excluded": False}


@pytest.fixture
def upgraded(tmp_path):
    restore((FIXTURES / "pre_seed_keys.sql").read_text(encoding="utf-8"), tmp_path)
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
        yield client


@pytest.fixture
def fresh(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
        yield client


def by_name(client) -> dict[str, dict]:
    return {item["name"]: item for item in client.get("/api/categories").json()}


def keys(client) -> dict[str, tuple]:
    return {item["name"]: (item["seed_key"], item["group_key"]) for item in client.get("/api/categories").json()}


def edit(client, current: str, **changes) -> dict:
    """PUT the whole record of the category now named `current` with `changes` applied, as the UI does."""
    item = by_name(client)[current]
    values = {"name": item["name"], "group": item["group"], "color": item["color"], "excluded": item["excluded"],
              **changes}
    response = client.put(f"/api/categories/{item['id']}", json=values)
    assert response.status_code == 200, response.text
    return response.json()


def test_the_fixture_is_a_database_from_before_the_column(tmp_path):
    restore((FIXTURES / "pre_seed_keys.sql").read_text(encoding="utf-8"), tmp_path)
    with closing(sqlite3.connect(tmp_path / DATABASE_NAME)) as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(categories)")}
    assert "seed_key" not in columns and "role" in columns


def test_migration_keys_what_still_reads_as_a_starter_category(upgraded):
    found = keys(upgraded)
    assert found["Salary"] == ("salary", "income")
    assert found["Card settlement"] == ("card_settlement", "transfers")
    assert found["Internal transfer"] == ("internal_transfer", "transfers")
    # Renamed, moved or the owner's own: no key, so the UI shows them as stored.
    assert found["Lebensmittel"] == (None, None)
    assert found["Spending"] == (None, None)
    assert found["Utilities"] == (None, None)
    assert found["Trips"] == (None, None)
    keyed = [name for name, pair in found.items() if pair[0]]
    assert len(keyed) == len(defaults.CATEGORIES) + 1 - 3  # every starter, Card settlement, minus the three changed


def test_migration_runs_once_and_never_returns_a_cleared_key(tmp_path):
    restore((FIXTURES / "pre_seed_keys.sql").read_text(encoding="utf-8"), tmp_path)
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
        before = keys(client)
        edit(client, "Salary", name="Gehalt")
        own = client.post("/api/categories", json={"name": "Salary", **OWN, "group": "Income"}).json()
        assert own["seed_key"] is None
    # A second start repeats the step: it must not key the owner's own "Salary" now that the real one is gone.
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
        after = keys(client)
    assert after["Gehalt"] == (None, "income") and after["Salary"] == (None, None)
    assert {name: pair for name, pair in after.items() if name not in ("Gehalt", "Salary")} == \
        {name: pair for name, pair in before.items() if name != "Salary"}


def test_a_new_database_is_seeded_with_every_key(fresh):
    found = keys(fresh)
    assert len(found) == len(defaults.CATEGORIES) + 1
    assert all(seed and group for seed, group in found.values())
    assert found["Rent & housing"] == ("rent_housing", "fixed_costs")


def test_renaming_clears_the_seed_key_but_not_an_edit_of_something_else(fresh):
    recolored = edit(fresh, "Groceries", color="#abcdef", excluded=True)
    assert (recolored["seed_key"], recolored["group_key"]) == ("groceries", "daily_life")
    renamed = edit(fresh, "Groceries", name="Lebensmittel")
    assert (renamed["seed_key"], renamed["group_key"]) == (None, "daily_life")
    assert edit(fresh, "Lebensmittel", name="Groceries")["seed_key"] is None  # typing the old text back is a new name


def test_a_change_of_case_is_a_rename(fresh):
    assert edit(fresh, "Groceries", name="groceries")["seed_key"] is None


def test_moving_to_another_group_clears_the_group_key_only(fresh):
    moved = edit(fresh, "Transport", group="Mobility")
    assert (moved["seed_key"], moved["group_key"]) == ("transport", None)
    assert keys(fresh)["Transport"] == ("transport", None)
    assert keys(fresh)["Groceries"] == ("groceries", "daily_life")  # a sibling of the old group is untouched


def test_a_category_the_owner_creates_never_has_a_key_even_under_a_starter_name(fresh):
    edit(fresh, "Salary", name="Gehalt")
    created = fresh.post("/api/categories", json={"name": "Salary", "group": "Income", "color": "#123456",
                                                  "excluded": False})
    assert created.status_code == 200
    assert (created.json()["seed_key"], created.json()["group_key"]) == (None, None)
    assert keys(fresh)["Salary"] == (None, None)


def test_a_database_reset_seeds_the_keys_again(fresh):
    edit(fresh, "Salary", name="Gehalt")
    assert fresh.delete("/api/data").status_code == 204
    assert keys(fresh)["Salary"] == ("salary", "income")


def test_every_starter_name_and_group_has_a_unique_snake_case_key():
    starters = [*defaults.CATEGORIES, defaults.CARD_SETTLEMENT_CATEGORY]
    assert {name for name, *_ in starters} == set(defaults.CATEGORY_KEYS)
    assert {group for _, group, *_ in starters} == set(defaults.GROUP_KEYS)
    for table in (defaults.CATEGORY_KEYS, defaults.GROUP_KEYS):
        assert len(set(table.values())) == len(table)
        assert all(re.fullmatch(r"[a-z]+(_[a-z]+)*", key) for key in table.values())


def test_the_store_keeps_the_column_on_a_database_that_already_has_it(tmp_path):
    Store(tmp_path / DATABASE_NAME).close()
    store = Store(tmp_path / DATABASE_NAME)
    assert store.get_category(1)["seed_key"] == "salary"
    store.close()
