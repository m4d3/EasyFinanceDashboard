"""Split bookings: one booking allocated to several categories, stored as parts under the booking's own id.

Server side: a EUR 90.00 debit split 65/25 keeps its parts through a refused total, a reimport of the same
file, every rule pass, an upgrade of an older database, a category deletion and the removal and restoring of
the split; the export writes one row per part; a bulk category change leaves a split booking alone and counts
it. The category totals that read the parts are pinned in frontend/src/lib/split.test.ts. All data synthetic.
"""
import base64
from contextlib import closing
import csv
import sqlite3

from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.app.paths import DATABASE_NAME
from backend.app.store import Store

HOSTS = ("testserver",)
HEADER = "Buchungstag;Empfänger;Verwendungszweck;Betrag;Währung"
ROWS = ["03.11.2026;Kaufhaus Nord;Wocheneinkauf;-90,00;EUR",
        "05.11.2026;Stadtwerke Beispiel;Strom November;-40,00;EUR"]


def upload(rows=ROWS) -> dict:
    content = ("\r\n".join([HEADER, *rows]) + "\r\n").encode("utf-8")
    return {"file_name": "Umsaetze.csv", "content_base64": base64.b64encode(content).decode()}


@pytest.fixture
def book(tmp_path):
    with TestClient(create_app(tmp_path, HOSTS)) as client:
        assert client.post("/api/imports", json=upload()).status_code == 200
        categories = {item["name"]: item["id"] for item in client.get("/api/categories").json()}
        household = client.post("/api/categories", json={"name": "Household", "group": "Daily life"}).json()["id"]
        yield client, tmp_path / DATABASE_NAME, categories["Groceries"], household


def bookings(client) -> dict[int, dict]:
    return {item["id"]: item for item in client.get("/api/transactions").json()}


def purchase(client) -> dict:
    return next(item for item in client.get("/api/transactions").json() if item["amount_cents"] == -9000)


def split(client, booking_id: int, *parts: tuple[int, int]):
    return client.put(f"/api/transactions/{booking_id}/split",
                      json={"parts": [{"category_id": category, "amount_cents": cents} for category, cents in parts]})


def parts_of(item: dict) -> list[tuple[int | None, int]]:
    return [(part["category_id"], part["amount_cents"]) for part in item["splits"]]


def exported(response) -> list[dict]:
    assert response.status_code == 200
    header, *rows = csv.reader(response.text.lstrip("﻿").splitlines(), delimiter=";")
    return [dict(zip(header, row)) for row in rows]


def test_a_purchase_split_65_25_keeps_one_booking_of_minus_90_with_two_parts(book):
    client, _, groceries, household = book
    item = purchase(client)
    assert parts_of(item) == [], "a legacy unsplit booking carries no parts"
    assert split(client, item["id"], (groceries, -6500), (household, -2500)).status_code == 204
    after = bookings(client)
    assert len(after) == 2, "still one row per booking: the parts are no bookings of their own"
    assert after[item["id"]]["amount_cents"] == -9000, "the account movement stays the whole amount"
    assert parts_of(after[item["id"]]) == [(groceries, -6500), (household, -2500)]


def test_a_total_one_cent_short_is_refused_and_the_earlier_split_stays(book):
    client, _, groceries, household = book
    item = purchase(client)
    split(client, item["id"], (groceries, -6500), (household, -2500))
    refused = split(client, item["id"], (groceries, -6499), (household, -2500))
    assert refused.status_code == 422
    assert (refused.json()["code"], refused.json()["params"]) == (
        "split_sum_mismatch", {"parts": "-89.99", "amount": "-90.00", "currency": "EUR"})
    assert parts_of(bookings(client)[item["id"]]) == [(groceries, -6500), (household, -2500)]


def test_one_part_a_zero_part_or_a_missing_category_is_refused_without_a_write(book):
    client, _, groceries, household = book
    item = purchase(client)
    split(client, item["id"], (groceries, -6500), (household, -2500))
    assert split(client, item["id"], (groceries, -9000)).json()["code"] == "request_invalid"
    assert split(client, item["id"], (groceries, -9000), (household, 0)).json()["code"] == "request_invalid"
    ghost = split(client, item["id"], (groceries, -6500), (99_999, -2500))
    assert (ghost.status_code, ghost.json()["code"]) == (404, "category_not_found")
    assert split(client, 99_999, (groceries, -6500), (household, -2500)).json()["code"] == "bookings_not_found"
    assert parts_of(bookings(client)[item["id"]]) == [(groceries, -6500), (household, -2500)]


def test_signed_parts_may_mix_directions_when_they_add_up(book):
    """A purchase with a deposit refunded on the same receipt: -100.00 goods and +10.00 back is -90.00."""
    client, _, groceries, household = book
    item = purchase(client)
    assert split(client, item["id"], (groceries, -10000), (household, 1000)).status_code == 204
    assert parts_of(bookings(client)[item["id"]]) == [(groceries, -10000), (household, 1000)]


def test_reimport_and_every_rule_pass_keep_one_booking_and_the_same_parts(book):
    client, _, groceries, household = book
    item = purchase(client)
    split(client, item["id"], (groceries, -6500), (household, -2500))
    before = bookings(client)
    again = client.post("/api/imports", json=upload())
    assert (again.status_code, again.json()["rows_new"]) == (200, 0), "the same file adds no booking"
    rule = client.post("/api/rules", json={"pattern": "Kaufhaus", "category_id": household}).json()
    client.delete(f"/api/rules/{rule['id']}")
    after = bookings(client)
    assert sorted(after) == sorted(before), "the purchase is the same one booking, by id"
    assert parts_of(after[item["id"]]) == [(groceries, -6500), (household, -2500)]


def test_a_bulk_category_change_leaves_a_split_booking_alone_and_counts_it(book):
    client, _, groceries, household = book
    item = purchase(client)
    other = next(key for key in bookings(client) if key != item["id"])
    split(client, item["id"], (groceries, -6500), (household, -2500))
    before = bookings(client)[item["id"]]
    answer = client.patch("/api/transactions", json={"ids": [item["id"], other], "set_category": True,
                                                     "category_id": household})
    assert answer.json() == {"updated": 2, "skipped": 1}
    after = bookings(client)
    assert after[other]["category_id"] == household
    assert (after[item["id"]]["category_id"], parts_of(after[item["id"]])) == (
        before["category_id"], [(groceries, -6500), (household, -2500)])
    cleared = client.patch("/api/transactions", json={"ids": [item["id"]], "set_category": True, "category_id": None})
    assert cleared.json() == {"updated": 1, "skipped": 1}
    tagged = client.patch("/api/transactions", json={"ids": [item["id"], other], "add_tags": ["Receipt"]})
    assert tagged.json() == {"updated": 2}, "a tag is no category change: nothing is skipped"
    assert "Receipt" in bookings(client)[item["id"]]["tags"]


def test_both_exports_write_one_row_per_part_with_the_booking_id_and_whole_amount(book):
    client, _, groceries, household = book
    item = purchase(client)
    other = next(value for key, value in bookings(client).items() if key != item["id"])
    split(client, item["id"], (groceries, -6500), (household, -2500))
    for rows in (exported(client.get("/api/export")),
                 exported(client.post("/api/export", json={"ids": [item["id"], other["id"]]}))):
        parts = [row for row in rows if row["Booking ID"] == str(item["id"])]
        assert [(row["Category"], row["Amount"], row["Booking amount"]) for row in parts] == [
            ("Groceries", "-65,00", "-90,00"), ("Household", "-25,00", "-90,00")]
        assert {row["Counterparty"] for row in parts} == {"Kaufhaus Nord"}
        unsplit = [row for row in rows if row["Booking ID"] == str(other["id"])]
        assert [(row["Amount"], row["Booking amount"]) for row in unsplit] == [("-40,00", "-40,00")]


def test_removing_the_split_and_restoring_it_round_trips(book):
    """The UI's Undo after Remove split puts the same parts back."""
    client, _, groceries, household = book
    item = purchase(client)
    split(client, item["id"], (groceries, -6500), (household, -2500))
    assert client.delete(f"/api/transactions/{item['id']}/split").status_code == 204
    assert parts_of(bookings(client)[item["id"]]) == []
    assert client.delete(f"/api/transactions/{item['id']}/split").status_code == 204, "removing none changes nothing"
    split(client, item["id"], (groceries, -6500), (household, -2500))
    assert parts_of(bookings(client)[item["id"]]) == [(groceries, -6500), (household, -2500)]
    assert client.delete("/api/transactions/99999/split").json()["code"] == "bookings_not_found"


def test_deleting_the_import_takes_the_parts_along_so_a_reused_id_starts_unsplit(book):
    client, path, groceries, household = book
    item = purchase(client)
    split(client, item["id"], (groceries, -6500), (household, -2500))
    for record in client.get("/api/imports").json():
        client.delete(f"/api/imports/{record['id']}")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT COUNT(*) FROM transaction_splits").fetchone()[0] == 0
    client.post("/api/imports", json=upload())
    assert item["id"] in bookings(client), "SQLite hands the freed id to the new booking"
    assert all(parts_of(value) == [] for value in bookings(client).values())


def test_a_deleted_category_leaves_its_part_uncategorised_and_the_sum_whole(book):
    client, _, groceries, household = book
    item = purchase(client)
    split(client, item["id"], (groceries, -6500), (household, -2500))
    counts = {value["id"]: value["transaction_count"] for value in client.get("/api/categories").json()}
    assert counts[household] == 1, "a part counts its booking under the part's category"
    client.delete(f"/api/categories/{household}")
    assert parts_of(bookings(client)[item["id"]]) == [(groceries, -6500), (None, -2500)]


def test_reset_clears_the_parts(book):
    client, path, groceries, household = book
    split(client, purchase(client)["id"], (groceries, -6500), (household, -2500))
    assert client.delete("/api/data").status_code == 204
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT COUNT(*) FROM transaction_splits").fetchone()[0] == 0


def test_an_older_database_gains_the_table_once_and_keeps_its_bookings(tmp_path):
    """Upgrade: a database written before split bookings opens with every booking unsplit; opening it again
    keeps a split made in between."""
    path = tmp_path / DATABASE_NAME
    with TestClient(create_app(tmp_path, HOSTS)) as client:
        client.post("/api/imports", json=upload())
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE transaction_splits")
    store = Store(path)
    listed = store.list_transactions()
    assert len(listed) == 2 and all(item["splits"] == [] for item in listed)
    purchase_id = next(item["id"] for item in listed if item["amount_cents"] == -9000)
    groceries, shopping = (next(item["id"] for item in store.list_categories() if item["name"] == name)
                           for name in ("Groceries", "Shopping"))
    store.set_split(purchase_id, [(groceries, -6500), (shopping, -2500)])
    store.close()
    reopened = Store(path)
    assert [item["splits"] for item in reopened.list_transactions() if item["id"] == purchase_id] == [
        [{"category_id": groceries, "amount_cents": -6500}, {"category_id": shopping, "amount_cents": -2500}]]
    reopened.close()
