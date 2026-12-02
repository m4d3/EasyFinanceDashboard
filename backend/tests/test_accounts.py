"""Accounts: older databases migrate, import options apply, and kinds drive card settlement."""
import base64
from datetime import date
import sqlite3

from fastapi.testclient import TestClient
import pytest

from backend.app.csv_import import parse_csv
from backend.app.main import create_app
from backend.app.store import Store
from backend.tests.sample_export import export

TEST_HOSTS = ("testserver",)
GIRO = "DE02120300000000202051"


def upload(content: bytes, name="Umsaetze.csv", **options):
    return {"file_name": name, "content_base64": base64.b64encode(content).decode(), **options}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


def test_a_database_from_before_accounts_migrates(tmp_path):
    path = tmp_path / "finance.sqlite3"
    store = Store(path)
    store.add_import("old.csv", "Atruvia", parse_csv(export(end=date(2024, 2, 1))).rows)
    store.close()
    # Turn it back into the earlier schema: no accounts table, no card settlement category.
    db = sqlite3.connect(path)
    db.executescript("DROP TABLE accounts; DELETE FROM meta WHERE key = 'card_settlement'; "
                     "DELETE FROM categories WHERE name = 'Card settlement';")
    db.commit()
    db.close()
    migrated = Store(path)
    accounts = migrated.list_accounts()
    assert [(item["key"], item["kind"], item["transactions"] > 0) for item in accounts] == [(GIRO, "checking", True)]
    assert any(category["name"] == "Card settlement" for category in migrated.list_categories())
    migrated.close()


def test_import_options_name_the_account_and_survive_reimport(client):
    first = upload(export(end=date(2024, 3, 31)), account_name="Haushaltskonto", account_kind="checking")
    preview = client.post("/api/imports/preview", json=first).json()
    assert preview["accounts"][0]["key"] == GIRO
    assert not preview["accounts"][0]["known"]
    client.post("/api/imports", json=first)
    again = client.post("/api/imports/preview", json=upload(export(end=date(2024, 6, 30)))).json()
    assert again["accounts"][0] == {"key": GIRO, "name": "Haushaltskonto", "kind": "checking",
                                    "bank": "Atruvia (GLS Bank / Volksbank)", "known": True}
    client.post("/api/imports", json=upload(export(end=date(2024, 6, 30))))
    assert client.get("/api/accounts").json()[0]["name"] == "Haushaltskonto"


def test_changing_only_the_kind_at_import_keeps_the_owners_name(client):
    client.post("/api/imports", json=upload(export(end=date(2024, 3, 31)), account_name="Haushaltskonto"))
    client.post("/api/imports", json=upload(export(end=date(2024, 6, 30)), account_kind="savings"))
    account = client.get("/api/accounts").json()[0]
    assert (account["name"], account["kind"]) == ("Haushaltskonto", "savings")


DKB_HEADER = ('"Buchungsdatum";"Wertstellung";"Status";"Zahlungspflichtige*r";"Zahlungsempfänger*in";'
              '"Verwendungszweck";"Umsatztyp";"IBAN";"Betrag (€)";"Gläubiger-ID";"Mandatsreferenz";"Kundenreferenz"')
CHECKING = "\r\n".join([
    '"Girokonto";"DE12 1203 0000 1234 5678 90"', '""', DKB_HEADER,
    '"14.03.25";"14.03.25";"Gebucht";"Max Mustermann";"DKB AG";"Kreditkartenabrechnung 4930 **** 1234";"Ausgang";'
    '"";"-456,12 €";"";"";""',
    '"10.03.25";"10.03.25";"Gebucht";"Max Mustermann";"REWE Markt GmbH";"Einkauf";"Ausgang";"";"-42,10 €";"";"";""',
]).encode("utf-8-sig")
CARD = "\r\n".join([
    '"Karte";"Visa Kreditkarte 4930 •••• •••• 1234"', '""',
    '"Belegdatum";"Wertstellung";"Status";"Beschreibung";"Umsatztyp";"Betrag";"Fremdwährungsbetrag"',
    '"12.03.25";"13.03.25";"Gebucht";"AMAZON MARKETPLACE";"Im Geschäft";"-29,99 €";""',
    '"15.03.25";"15.03.25";"Gebucht";"Ausgleich Kreditkarte gem. Abrechnung v. 28.02.25";"Lastschrift";"456,12 €";""',
]).encode("utf-8-sig")


def categories_by_amount(store: Store) -> dict[int, str]:
    names = {category["id"]: category["name"] for category in store.list_categories()}
    return {row["amount_cents"]: names.get(row["category_id"], "") for row in store.list_transactions()}


def test_a_card_settlement_counts_until_the_card_is_imported(tmp_path):
    store = Store(tmp_path / "finance.sqlite3")
    checking = parse_csv(CHECKING)
    store.add_import("giro.csv", checking.format, checking.rows, checking.accounts)
    # Without the card's bookings the settlement debit is the only record of that spending.
    assert categories_by_amount(store)[-45612] != "Card settlement"
    card = parse_csv(CARD)
    store.add_import("visa.csv", card.format, card.rows, card.accounts)
    after = categories_by_amount(store)
    assert (after[-45612], after[45612]) == ("Card settlement", "Card settlement")
    assert after[-2999] != "Card settlement" and after[-4210] != "Card settlement"
    # Removing the card import puts the debit back into the totals.
    visa_import = next(item["id"] for item in store.list_imports() if item["file_name"] == "visa.csv")
    store.delete_import(visa_import)
    assert categories_by_amount(store)[-45612] != "Card settlement"
    store.close()


def test_account_kind_can_be_changed(client):
    client.post("/api/imports", json=upload(export(end=date(2024, 1, 31))))
    changed = client.put("/api/accounts", json={"key": GIRO, "name": "Giro", "kind": "savings"}).json()
    assert (changed["name"], changed["kind"], changed["has_balance"]) == ("Giro", "savings", True)
    assert client.put("/api/accounts", json={"key": "nope", "name": "x", "kind": "checking"}).status_code == 404
