"""Review finding 9: a C24 export of a main account and a pocket keeps each on its own account,
keyed by its Kontonummer, while the payee's IBAN stays the payee's.

The pre-upgrade database (fixtures/pre_c24_pockets.sql) was written by the parser just before this
fix, which read no Kontonummer and stored every C24 booking under account:c24, by importing
OLDER below and giving the pocket's interest a note and a tag. Bookings an export brings again move
to their pocket with those edits; the others stay under account:c24 until an export holds them."""
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.tests.test_api import TEST_HOSTS, upload
from backend.tests.test_review_currency_identity import bookings, imported, previewed, restore
from backend.tests.test_review_multi_card import per_account

FIXTURES = Path(__file__).parent / "fixtures"
HEADER = ("Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,IBAN,BIC,Verwendungszweck,"
          "Beschreibung,Kontonummer,Kontoname,Kategorie,Unterkategorie,Bargeldabhebung")
PAYEE_IBAN = "DE75512108001245126199"
MAIN, POCKET = ("123456789", "Hauptkonto"), ("987654321", "Sparpocket")


def export(*bookings: tuple) -> bytes:
    """A C24 export; each booking is (type, day, amount, payee, payee IBAN, purpose, (number, name))."""
    rows = [f'{kind},{day},,"{amount} €",{payee},{iban},,{purpose},,{number},{name},,,'
            for kind, day, amount, payee, iban, purpose, (number, name) in bookings]
    return ("\r\n".join([HEADER, *rows]) + "\r\n").encode("utf-8-sig")


SALARY = ("Überweisung", "20.10.2026", "1250,00", "Nordlicht Software GmbH", PAYEE_IBAN, "Gehalt", MAIN)
GROCERIES = ("Online-Kartenzahlung", "22.10.2026", "-23,80", "REWE Markt GmbH", "", "Einkauf", MAIN)
INTEREST = ("Gutschrift", "25.10.2026", "0,42", "C24 Bank", "", "Zinsen", POCKET)
BONUS = ("Überweisung", "26.10.2026", "500,00", "Nordlicht Software GmbH", PAYEE_IBAN, "Bonus", POCKET)
LATER_GROCERIES = ("Online-Kartenzahlung", "30.10.2026", "-15,00", "REWE Markt GmbH", "", "Einkauf", MAIN)
LATER_INTEREST = ("Gutschrift", "31.10.2026", "0,40", "C24 Bank", "", "Zinsen Oktober", POCKET)
# Two overlapping exports: INTEREST and BONUS are in both.
OLDER = export(SALARY, GROCERIES, INTEREST, BONUS)
NEWER = export(INTEREST, BONUS, LATER_GROCERIES, LATER_INTEREST)
EXPECTED = {"123456789": (3, 121120), "987654321": (3, 50082)}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


@pytest.fixture
def upgraded(tmp_path):
    restore((FIXTURES / "pre_c24_pockets.sql").read_text(encoding="utf-8"), tmp_path)
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


def accounts(client: TestClient) -> dict[str, tuple[str, int]]:
    return {item["key"]: (item["name"], item["transactions"]) for item in client.get("/api/accounts").json()}


def test_each_pocket_is_an_account_of_its_own(client):
    preview = client.post("/api/imports/preview", json=upload(OLDER, "c24.csv")).json()
    assert [(item["key"], item["name"], item["kind"]) for item in preview["accounts"]] == [
        ("123456789", "Hauptkonto", "checking"), ("987654321", "Sparpocket", "checking")]
    assert imported(client, OLDER, "older.csv") == 4
    assert previewed(client, NEWER, "newer.csv") == 2
    assert imported(client, NEWER, "newer.csv") == 2
    assert per_account(client) == EXPECTED
    assert accounts(client) == {"123456789": ("Hauptkonto", 3), "987654321": ("Sparpocket", 3)}
    payees = {(item["counterparty"], item["counterparty_iban"]) for item in client.get("/api/transactions").json()}
    assert ("Nordlicht Software GmbH", PAYEE_IBAN) in payees
    assert not any(iban in {MAIN[0], POCKET[0]} for _, iban in payees)
    assert [imported(client, content, "again.csv") for content in (OLDER, NEWER)] == [0, 0]


def test_bookings_stored_under_the_merged_key_move_to_their_pocket(upgraded):
    before = {item[0]: item for item in bookings(upgraded)}
    assert per_account(upgraded) == {"account:c24": (4, 172662)}
    assert previewed(upgraded, NEWER, "newer.csv") == 2
    assert imported(upgraded, NEWER, "newer.csv") == 2
    # The two bookings NEWER brings again moved with their ids and edits; OLDER's own two wait.
    assert per_account(upgraded) == {"account:c24": (2, 122620), "123456789": (1, -1500), "987654321": (3, 50082)}
    noted = next(item for item in upgraded.get("/api/transactions").json() if item["note"])
    assert (noted["account_iban"], noted["note"], noted["tags"]) == ("987654321", "pocket interest", ["savings"])
    assert {item[0]: item for item in bookings(upgraded) if item[0] in before} == before

    assert previewed(upgraded, OLDER, "older.csv") == 0
    assert imported(upgraded, OLDER, "older.csv") == 0
    assert per_account(upgraded) == EXPECTED
    assert set(accounts(upgraded)) == {"123456789", "987654321"}
    assert {item[0]: item for item in bookings(upgraded) if item[0] in before} == before
    assert [imported(upgraded, content, "again.csv") for content in (OLDER, NEWER)] == [0, 0]
