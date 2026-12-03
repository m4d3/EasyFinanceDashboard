import base64
from contextlib import closing
import csv
from datetime import date
import sqlite3
from urllib.parse import quote

from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.app.paths import DATABASE_NAME
from backend.app.store import Store
from backend.tests.sample_export import export

TEST_HOSTS = ("testserver",)


def upload(content: bytes, name="Umsaetze.csv"):
    return {"file_name": name, "content_base64": base64.b64encode(content).decode()}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


@pytest.fixture
def loaded(client):
    assert client.post("/api/imports", json=upload(export(end=date(2024, 12, 31)))).status_code == 200
    return client


def categories(client):
    return {item["name"]: item for item in client.get("/api/categories").json()}


def test_preview_then_overlapping_import_adds_only_new_bookings(client):
    first = export(end=date(2024, 12, 31))
    preview = client.post("/api/imports/preview", json=upload(first)).json()
    assert preview["rows_new"] == preview["rows_total"] > 300
    assert preview["first_date"] == "2024-01-01"
    assert preview["last_date"].startswith("2024-12")
    assert client.post("/api/imports", json=upload(first)).json()["rows_new"] == preview["rows_total"]
    overlapping = export(start=date(2024, 1, 1), end=date(2025, 6, 30))
    second = client.post("/api/imports/preview", json=upload(overlapping)).json()
    assert second["rows_duplicate"] == preview["rows_total"]
    assert client.post("/api/imports", json=upload(overlapping)).json()["rows_new"] == second["rows_new"]
    assert len(client.get("/api/transactions").json()) == second["rows_total"]


def test_starter_rules_categorise_on_import(loaded):
    names = {item["id"]: item["name"] for item in loaded.get("/api/categories").json()}
    by_counterparty = {item["counterparty"]: names.get(item["category_id"])
                       for item in loaded.get("/api/transactions").json()}
    assert by_counterparty["REWE Markt GmbH"] == "Groceries"
    assert by_counterparty["Nordlicht Software GmbH"] == "Salary"
    assert by_counterparty["Hausverwaltung Sonnenhof"] == "Rent & housing"
    assert by_counterparty["Netflix International B.V."] == "Subscriptions"


def test_manual_category_survives_rule_changes_and_clearing_returns_to_rules(loaded):
    groups = categories(loaded)
    rewe = [item["id"] for item in loaded.get("/api/transactions").json() if item["counterparty"] == "REWE Markt GmbH"]
    change = {"ids": rewe[:1], "set_category": True, "category_id": groups["Dining out"]["id"], "add_tags": ["party"]}
    assert loaded.patch("/api/transactions", json=change).json() == {"updated": 1}
    loaded.post("/api/rules", json={"pattern": "rewe", "field": "counterparty", "category_id": groups["Shopping"]["id"]})
    current = {item["id"]: item for item in loaded.get("/api/transactions").json()}
    assert current[rewe[0]]["category_id"] == groups["Dining out"]["id"]
    assert current[rewe[0]]["tags"] == ["party"]
    assert current[rewe[1]]["category_id"] == groups["Shopping"]["id"]
    loaded.patch("/api/transactions", json={"ids": rewe[:1], "set_category": True, "category_id": None})
    current = {item["id"]: item for item in loaded.get("/api/transactions").json()}
    assert current[rewe[0]]["category_id"] == groups["Shopping"]["id"]
    assert not current[rewe[0]]["category_manual"]


def test_rule_tags_follow_the_rule(loaded):
    rule = loaded.post("/api/rules", json={"pattern": "netflix", "tags": ["streaming"]}).json()
    assert loaded.get("/api/tags").json() == [{"name": "streaming", "count": 12}]
    assert loaded.post("/api/rules/test", json={"pattern": "netflix"}).json()["matches"] == 12
    loaded.post("/api/tags/rename", json={"old": "streaming", "new": "video"})
    assert loaded.get("/api/rules").json()[0]["tags"] == ["video"]
    loaded.delete(f"/api/rules/{rule['id']}")
    assert loaded.get("/api/tags").json() == []


def test_deleting_a_tag_removes_it_from_every_rule(loaded):
    for pattern in ("netflix", "funkfunk"):
        loaded.post("/api/rules", json={"pattern": pattern, "tags": ["abo", "monthly"]})
    loaded.delete("/api/tags/abo")
    assert [rule["tags"] for rule in loaded.get("/api/rules").json()[:2]] == [["monthly"], ["monthly"]]
    assert [tag["name"] for tag in loaded.get("/api/tags").json()] == ["monthly"]


def test_a_tag_with_a_slash_can_be_deleted(loaded):
    rewe = [item["id"] for item in loaded.get("/api/transactions").json() if item["counterparty"] == "REWE Markt GmbH"]
    loaded.patch("/api/transactions", json={"ids": rewe[:2], "add_tags": ["Urlaub 2025/26"]})
    # The generated client encodes path values with encodeURIComponent.
    assert loaded.delete(f"/api/tags/{quote('Urlaub 2025/26', safe='')}").status_code == 204
    assert loaded.get("/api/tags").json() == []


def test_invalid_regex_rule_explains_the_problem(client):
    response = client.post("/api/rules", json={"pattern": "(", "match_type": "regex"})
    assert response.status_code == 422
    assert "regular expression" in response.json()["detail"]


def test_recurring_status_is_remembered(loaded):
    series = loaded.get("/api/recurring").json()
    rent = next(item for item in series if item["name"] == "Hausverwaltung Sonnenhof")
    assert rent["status"] == "auto"
    loaded.put("/api/recurring/status", json={"key": rent["key"], "status": "ignored"})
    again = next(item for item in loaded.get("/api/recurring").json() if item["key"] == rent["key"])
    assert again["status"] == "ignored"


def rent_of(client):
    return next(item for item in client.get("/api/recurring").json() if item["name"] == "Hausverwaltung Sonnenhof")


def test_recurring_status_follows_the_bookings_when_the_key_changes(loaded, tmp_path):
    key = rent_of(loaded)["key"]
    loaded.put("/api/recurring/status", json={"key": key, "status": "ignored"})
    # A price rise or a new cadence renames the series; the status was saved under the old name.
    with closing(sqlite3.connect(tmp_path / DATABASE_NAME)) as db, db:
        db.execute("UPDATE recurring_status SET key = 'n:hausverwaltung sonnenhof:out:bimonthly'")
    assert rent_of(loaded)["status"] == "ignored"
    # Counting it again clears the old entry too, instead of leaving the series ignored.
    loaded.put("/api/recurring/status", json={"key": key, "status": "auto"})
    assert rent_of(loaded)["status"] == "auto"
    assert loaded.put("/api/recurring/status", json={"key": "n:gone:out:monthly", "status": "ignored"}).status_code == 404


def test_a_status_saved_before_bookings_were_kept_gets_them_on_upgrade(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
        client.post("/api/imports", json=upload(export(end=date(2024, 12, 31))))
        key = rent_of(client)["key"]
    # The earlier schema: no bookings beside a status, and no record of the upgrade.
    with closing(sqlite3.connect(tmp_path / DATABASE_NAME)) as db, db:
        db.executescript(f"DROP TABLE recurring_status; DELETE FROM meta WHERE key = 'recurring_ids'; "
                         f"CREATE TABLE recurring_status (key TEXT PRIMARY KEY, status TEXT NOT NULL); "
                         f"INSERT INTO recurring_status VALUES ('{key}', 'confirmed');")
    store = Store(tmp_path / DATABASE_NAME)
    status, booked = store.recurring_statuses()[key]
    store.close()
    assert status == "confirmed" and len(booked) >= 12


def test_category_names_are_unique_and_deleting_uncategorises(loaded):
    assert loaded.post("/api/categories", json={"name": "groceries"}).status_code == 409
    groceries = categories(loaded)["Groceries"]
    assert groceries["transaction_count"] > 100
    loaded.delete(f"/api/categories/{groceries['id']}")
    assert all(item["category_id"] != groceries["id"] for item in loaded.get("/api/transactions").json())


def test_export_and_delete_import(loaded):
    exported = loaded.get("/api/export")
    assert exported.headers["content-type"].startswith("text/csv")
    assert "Groceries" in exported.text
    imported = loaded.get("/api/imports").json()[0]
    assert loaded.delete(f"/api/imports/{imported['id']}").status_code == 204
    assert loaded.get("/api/transactions").json() == []


def test_export_never_hands_a_spreadsheet_a_formula(loaded):
    rewe = next(item["id"] for item in loaded.get("/api/transactions").json() if item["counterparty"] == "REWE Markt GmbH")
    loaded.patch("/api/transactions", json={"ids": [rewe], "note": '=HYPERLINK("http://x","y")'})
    lines = loaded.get("/api/export").text.splitlines()
    assert any(';"\'=HYPERLINK(""http://x"",""y"")";' in line for line in lines)
    # Amounts keep their sign: only text columns are guarded.
    assert all(not cell.startswith("=") for line in lines for cell in line.split(";"))
    assert any(";-" in line for line in lines)


def test_export_guards_every_text_column(loaded, tmp_path):
    """Account and currency come from the imported file too, so a crafted export can put a formula there."""
    rewe = next(item["id"] for item in loaded.get("/api/transactions").json() if item["counterparty"] == "REWE Markt GmbH")
    category = loaded.post("/api/categories", json={"name": "=Category", "color": "#336699"}).json()
    loaded.patch("/api/transactions", json={"ids": [rewe], "set_category": True, "category_id": category["id"],
                                             "add_tags": ["=Tag"], "note": "=Note"})
    with closing(sqlite3.connect(tmp_path / DATABASE_NAME)) as db, db:
        db.execute("UPDATE transactions SET account_iban = '=Account', counterparty = '+Counterparty', "
                   "counterparty_iban = '-Iban', booking_text = '@Text', purpose = '=Purpose', currency = '=Cur' "
                   "WHERE id = ?", (rewe,))
    header, *rows = csv.reader(loaded.get("/api/export").text.lstrip("﻿").splitlines(), delimiter=";")
    row = dict(zip(header, next(row for row in rows if row[2] == "'+Counterparty")))
    # The two columns the split-booking export added are numbers the app writes itself, not imported text.
    assert (row["Booking ID"], row["Booking amount"]) == (str(rewe), row["Amount"])
    texts = {name: value for name, value in row.items() if name not in ("Date", "Amount", "Booking ID", "Booking amount")}
    assert texts == {"Account": "'=Account", "Counterparty": "'+Counterparty", "Counterparty IBAN": "'-Iban",
                     "Booking text": "'@Text", "Purpose": "'=Purpose", "Currency": "'=Cur",
                     "Category": "'=Category", "Tags": "'=Tag", "Note": "'=Note"}


def test_empty_and_foreign_files_are_refused_with_guidance(client):
    header_only = export(start=date(2024, 1, 2), end=date(2024, 1, 1))
    assert "no booked transactions" in client.post("/api/imports", json=upload(header_only)).json()["detail"]
    assert client.post("/api/imports", json={"file_name": "x.csv", "content_base64": "%%"}).status_code == 400


def test_foreign_hosts_and_cross_origin_writes_are_refused(tmp_path):
    with TestClient(create_app(tmp_path)) as strict:
        assert strict.get("/api/info").status_code == 403
        assert strict.get("/api/info", headers={"host": "127.0.0.1:9000"}).status_code == 200
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
        refused = client.delete("/api/data", headers={"origin": "https://evil.example"})
        assert refused.status_code == 403
        allowed = client.delete("/api/data", headers={"origin": "http://testserver"})
        assert allowed.status_code == 204
        assert "connect-src 'self'" in allowed.headers["content-security-policy"]


def test_reset_restores_the_starter_set(loaded):
    loaded.delete("/api/data")
    assert loaded.get("/api/info").json()["transactions"] == 0
    assert "Groceries" in categories(loaded)
