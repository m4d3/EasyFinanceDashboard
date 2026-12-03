"""Export these results: the file holds exactly the bookings the Transactions page shows, in its order.

The page sends the ids of its complete ordered list; the server formats them with the same writer the full
export uses. Everything here is synthetic (backend/tests/sample_export.py plus invented edits).
"""
import base64
from contextlib import closing
import csv
from datetime import date
import sqlite3

from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.app.paths import DATABASE_NAME
from backend.tests.sample_export import export

OTHER_ACCOUNT = "DE89370400440532013000"
FORMULA_PAYEE = "=HYPERLINK(\"http://x\",\"y\")"
QUOTED_PURPOSE = 'Rate 1;2 "Quote"'


@pytest.fixture
def book(tmp_path):
    with TestClient(create_app(tmp_path, ("testserver",))) as client:
        content = base64.b64encode(export(end=date(2024, 12, 31))).decode()
        assert client.post("/api/imports", json={"file_name": "u.csv", "content_base64": content}).status_code == 200
        yield client, tmp_path / DATABASE_NAME


def sql(path, statement, *values):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(statement, values)


def parsed(response):
    assert response.status_code == 200
    header, *rows = csv.reader(response.text.lstrip("﻿").splitlines(), delimiter=";")
    return [dict(zip(header, row)) for row in rows]


def displayed(client, scope):
    """What the page lists for tag "keep", the account `scope` and the date column reversed (oldest first)."""
    newest_first = client.get("/api/transactions").json()
    shown = [tx for tx in newest_first if "keep" in tx["tags"] and tx["account_iban"] == scope]
    return list(reversed(shown))


def prepare(client, path):
    """Tag half the bookings, move every third to a second account, and plant the three awkward rows."""
    txs = client.get("/api/transactions").json()
    scope = txs[0]["account_iban"]  # the sample export holds one account; every third booking leaves it
    client.patch("/api/transactions", json={"ids": [tx["id"] for tx in txs[::2]], "add_tags": ["keep"]})
    for tx in txs[::3]:
        sql(path, "UPDATE transactions SET account_iban = ? WHERE id = ?", OTHER_ACCOUNT, tx["id"])
    kept = displayed(client, scope)
    sql(path, "UPDATE transactions SET currency = 'USD' WHERE id = ?", kept[5]["id"])
    sql(path, "UPDATE transactions SET counterparty = ? WHERE id = ?", FORMULA_PAYEE, kept[6]["id"])
    sql(path, "UPDATE transactions SET purpose = ? WHERE id = ?", QUOTED_PURPOSE, kept[7]["id"])
    return scope


def test_the_file_holds_every_displayed_booking_in_displayed_order(book):
    client, path = book
    scope = prepare(client, path)
    shown = displayed(client, scope)
    assert len(shown) > 60, "more rows than any viewport mounts, so the offscreen ones are covered"

    rows = parsed(client.post("/api/export", json={"ids": [tx["id"] for tx in shown]}))

    assert len(rows) == len(shown)
    for tx, row in zip(shown, rows):
        guarded = tx["counterparty"]
        assert (row["Date"], row["Account"], row["Currency"], row["Tags"]) == (
            tx["booking_date"], scope, tx["currency"], ", ".join(tx["tags"]))
        assert row["Counterparty"] == ("'" + guarded if guarded[:1] in "=+-@" and guarded else guarded)
        assert row["Amount"] == f"{tx['amount_cents'] / 100:.2f}".replace(".", ",")
    assert [row["Date"] for row in rows] == sorted(row["Date"] for row in rows), "reversed sort: oldest first"
    assert {row["Currency"] for row in rows} == {"EUR", "USD"}, "each row keeps its own currency"
    assert any(row["Counterparty"] == "'" + FORMULA_PAYEE for row in rows), "a formula-leading payee is guarded"
    assert any(row["Purpose"] == QUOTED_PURPOSE for row in rows), "a quoted semicolon survives the round trip"


def test_the_full_export_still_holds_the_other_account(book):
    client, path = book
    scope = prepare(client, path)
    everything = parsed(client.get("/api/export"))
    assert len(everything) == len(client.get("/api/transactions").json())
    assert {row["Account"] for row in everything} == {scope, OTHER_ACCOUNT}


def test_the_ids_decide_the_order_and_a_repeated_id_adds_no_row(book):
    client, _ = book
    first, second, third = (tx["id"] for tx in client.get("/api/transactions").json()[:3])
    rows = parsed(client.post("/api/export", json={"ids": [third, first, third, second]}))
    by_id = {tx["id"]: tx for tx in client.get("/api/transactions").json()}
    assert [(row["Date"], row["Amount"]) for row in rows] == [
        (by_id[i]["booking_date"], f"{by_id[i]['amount_cents'] / 100:.2f}".replace(".", ",")) for i in (third, first, second)]


def test_an_empty_selection_is_refused_instead_of_writing_a_header_only_file(book):
    client, _ = book
    refused = client.post("/api/export", json={"ids": []})
    assert refused.status_code == 422
    assert refused.json()["code"] == "request_invalid"
    assert not refused.headers["content-type"].startswith("text/csv")


def test_a_booking_deleted_meanwhile_refuses_the_whole_export(book):
    client, path = book
    ids = [tx["id"] for tx in client.get("/api/transactions").json()[:10]]
    sql(path, "DELETE FROM transactions WHERE id = ?", ids[4])
    refused = client.post("/api/export", json={"ids": ids})
    assert refused.status_code == 404
    # Only some are gone: its own code, carrying how many, not the "none exist" one.
    assert (refused.json()["code"], refused.json()["params"]) == ("bookings_partly_missing", {"missing": 1})
    assert "1 of the selected bookings" in refused.json()["detail"]
    assert not refused.headers["content-type"].startswith("text/csv"), "no partial file is delivered"


def test_the_missing_count_ignores_a_repeated_id_and_the_all_gone_case_keeps_its_own_code(book):
    client, path = book
    ids = [tx["id"] for tx in client.get("/api/transactions").json()[:5]]
    sql(path, "DELETE FROM transactions WHERE id IN (?, ?)", ids[1], ids[2])
    partly = client.post("/api/export", json={"ids": [*ids, ids[1], ids[1]]})
    assert (partly.json()["code"], partly.json()["params"]) == ("bookings_partly_missing", {"missing": 2})
    gone = client.post("/api/export", json={"ids": [ids[1], ids[2], ids[2]]})
    assert (gone.json()["code"], gone.json()["params"]) == ("bookings_not_found", {})


# --- a category-filtered page: only the parts the filter selects --------------------------------------------


@pytest.fixture
def split_book(tmp_path):
    """A 90.00 purchase split 65 Groceries / 25 Household, a 10.00 one split 5 Household / 5 uncategorised."""
    rows = ["Buchungstag;Empfänger;Verwendungszweck;Betrag;Währung", "03.11.2026;Kaufhaus Nord;Wocheneinkauf;-90,00;EUR",
            "05.11.2026;Stadtwerke Beispiel;Strom;-40,00;EUR", "06.11.2026;Kiosk;Kleinkram;-10,00;EUR"]
    content = base64.b64encode(("\r\n".join(rows) + "\r\n").encode()).decode()
    with TestClient(create_app(tmp_path, ("testserver",))) as client:
        assert client.post("/api/imports", json={"file_name": "s.csv", "content_base64": content}).status_code == 200
        groceries = next(item["id"] for item in client.get("/api/categories").json() if item["name"] == "Groceries")
        household = client.post("/api/categories", json={"name": "Household", "group": "Daily life"}).json()["id"]
        by_amount = {item["amount_cents"]: item["id"] for item in client.get("/api/transactions").json()}

        def split(amount, *parts):
            body = {"parts": [{"category_id": category, "amount_cents": cents} for category, cents in parts]}
            assert client.put(f"/api/transactions/{by_amount[amount]}/split", json=body).status_code == 204

        split(-9000, (groceries, -6500), (household, -2500))
        split(-1000, (household, -500), (groceries, -500))
        # The part's category_id is null, as after its category was deleted.
        sql(tmp_path / DATABASE_NAME, "UPDATE transaction_splits SET category_id = NULL WHERE transaction_id = ? "
            "AND category_id = ?", by_amount[-1000], groceries)
        yield client, {"purchase": by_amount[-9000], "plain": by_amount[-4000], "kiosk": by_amount[-1000],
                       "groceries": groceries, "household": household}


def test_filtering_household_writes_only_the_25_part_and_the_file_sums_to_the_page_total(split_book):
    client, ids = split_book
    rows = parsed(client.post("/api/export", json={"ids": [ids["purchase"]], "categories": [ids["household"]]}))
    assert [(row["Category"], row["Amount"], row["Booking ID"], row["Booking amount"]) for row in rows] == [
        ("Household", "-25,00", str(ids["purchase"]), "-90,00")]


def test_without_a_category_filter_every_part_is_written_as_before(split_book):
    client, ids = split_book
    rows = parsed(client.post("/api/export", json={"ids": [ids["purchase"], ids["plain"]]}))
    assert [row["Amount"] for row in rows] == ["-65,00", "-25,00", "-40,00"]


def test_the_uncategorised_filter_writes_only_the_part_without_a_category(split_book):
    client, ids = split_book
    rows = parsed(client.post("/api/export", json={"ids": [ids["kiosk"]], "uncategorised": True}))
    assert [(row["Category"], row["Amount"], row["Booking amount"]) for row in rows] == [("", "-5,00", "-10,00")]


def test_an_unsplit_booking_keeps_its_one_row_under_a_category_filter(split_book):
    client, ids = split_book
    rows = parsed(client.post("/api/export", json={"ids": [ids["plain"]], "categories": [ids["household"]]}))
    assert [row["Amount"] for row in rows] == ["-40,00"]
