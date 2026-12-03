"""Review finding 3: an otherwise identical booking in another currency is a booking of its own.

The pre-upgrade database (fixtures/pre_currency_identity.sql) was written by the parser and store at
b0c2c26, the last version whose import identity ignored the currency, by importing FIRST below and
then giving the USD shop booking a note, a tag and a saved recurring status. The upgraded app must
read it, keep those links, and recognise every booking in it when its file comes again."""
from contextlib import closing
from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.app.paths import DATABASE_NAME
from backend.app.store import Store
from backend.tests.test_api import TEST_HOSTS, upload

FIXTURES = Path(__file__).parent / "fixtures"
ATRUVIA_HEADER = ("Bezeichnung Auftragskonto;IBAN Auftragskonto;BIC Auftragskonto;Bankname Auftragskonto;Buchungstag;"
                  "Valutadatum;Name Zahlungsbeteiligter;IBAN Zahlungsbeteiligter;BIC (SWIFT-Code) Zahlungsbeteiligter;"
                  "Buchungstext;Verwendungszweck;Betrag;Waehrung;Saldo nach Buchung;Bemerkung;Kategorie;Steuerrelevant;"
                  "Glaeubiger ID;Mandatsreferenz")

SHOP_USD = ("03.03.2026", "Shop Inc", "Order 42", "-12,00", "USD")
SHOP_EUR = ("03.03.2026", "Shop Inc", "Order 42", "-12,00", "EUR")
BAKERY = ("04.03.2026", "Bakery", "Bread", "-3,50", "EUR")
CAFE_USD = ("05.03.2026", "Cafe", "Coffee", "-4,00", "USD")
CAFE_EUR = ("05.03.2026", "Cafe", "Coffee", "-4,00", "EUR")


def atruvia(*bookings: tuple[str, str, str, str, str]) -> bytes:
    """A GLS Bank export of one account; each booking is (day, payee, purpose, amount, currency)."""
    rows = [f"Girokonto;DE11430609671234567800;GENODEM1GLS;GLS Bank;{day};{day};{payee};;;Kartenzahlung;{purpose};"
            f"{amount};{currency};;;;;;" for day, payee, purpose, amount, currency in bookings]
    return ("\r\n".join([ATRUVIA_HEADER, *rows]) + "\r\n").encode()


# Two genuine Bakery occurrences, and the Cafe pair the old identity counted as occurrences 0 and 1.
FIRST = atruvia(SHOP_USD, BAKERY, BAKERY, CAFE_USD, CAFE_EUR)
EUR_ONLY = atruvia(SHOP_EUR)
USD_ONLY = atruvia(SHOP_USD)


def restore(dump: str, folder: Path) -> None:
    """Write the database a fixture dump describes where create_app(folder) opens it."""
    with closing(sqlite3.connect(folder / DATABASE_NAME)) as db:
        db.executescript(dump)


def imported(client: TestClient, content: bytes, name: str) -> int:
    response = client.post("/api/imports", json=upload(content, name))
    assert response.status_code == 200, response.text
    return response.json()["rows_new"]


def previewed(client: TestClient, content: bytes, name: str) -> int:
    response = client.post("/api/imports/preview", json=upload(content, name))
    assert response.status_code == 200, response.text
    return response.json()["rows_new"]


def bookings(client: TestClient) -> list[tuple]:
    return sorted((item["id"], item["booking_date"], item["counterparty"], item["amount_cents"], item["currency"],
                   item["note"], tuple(item["tags"])) for item in client.get("/api/transactions").json())


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


@pytest.fixture
def upgraded(tmp_path):
    restore((FIXTURES / "pre_currency_identity.sql").read_text(encoding="utf-8"), tmp_path)
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
        yield client


def shop_status(folder: Path) -> tuple[str, frozenset[int]]:
    store = Store(folder / DATABASE_NAME)
    try:
        return store.recurring_statuses()["shop-inc"]
    finally:
        store.close()


@pytest.mark.parametrize("order", [(USD_ONLY, EUR_ONLY), (EUR_ONLY, USD_ONLY)], ids=["usd-first", "eur-first"])
def test_separate_files_in_two_currencies_both_import(client, order):
    assert [imported(client, content, f"file{index}.csv") for index, content in enumerate(order)] == [1, 1]
    assert sorted(item[4] for item in bookings(client)) == ["EUR", "USD"]
    assert [imported(client, content, "again.csv") for content in order] == [0, 0]


@pytest.mark.parametrize("together", [atruvia(SHOP_USD, SHOP_EUR), atruvia(SHOP_EUR, SHOP_USD)],
                         ids=["usd-first", "eur-first"])
def test_one_file_with_both_currencies_imports_both(client, together):
    assert previewed(client, together, "both.csv") == 2
    assert imported(client, together, "both.csv") == 2
    assert imported(client, EUR_ONLY, "eur.csv") == 0
    assert imported(client, USD_ONLY, "usd.csv") == 0


def test_a_pre_upgrade_database_keeps_its_bookings_and_takes_the_other_currency(upgraded, tmp_path):
    before = bookings(upgraded)
    assert len(before) == 5
    status = shop_status(tmp_path)
    shop = next(item for item in before if item[2] == "Shop Inc")
    assert shop[5:] == ("receipt kept", ("trip",)) and status == ("confirmed", frozenset({shop[0]}))

    assert previewed(upgraded, FIRST, "first.csv") == 0
    assert imported(upgraded, FIRST, "first.csv") == 0
    # Row ids, notes, tags, the two genuine Bakery occurrences and the saved status all survive.
    assert bookings(upgraded) == before
    assert shop_status(tmp_path) == status

    assert previewed(upgraded, EUR_ONLY, "eur.csv") == 1
    assert imported(upgraded, EUR_ONLY, "eur.csv") == 1
    after = bookings(upgraded)
    assert after[:5] == before and after[5][2:5] == ("Shop Inc", -1200, "EUR")
    assert [imported(upgraded, content, "again.csv") for content in (FIRST, EUR_ONLY, USD_ONLY)] == [0, 0, 0]
    assert bookings(upgraded) == after and shop_status(tmp_path) == status


def test_reopening_an_upgraded_database_twice_changes_nothing(tmp_path):
    restore((FIXTURES / "pre_currency_identity.sql").read_text(encoding="utf-8"), tmp_path)
    seen = []
    for _ in range(3):
        with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
            seen.append((bookings(client), previewed(client, FIRST, "first.csv"), previewed(client, EUR_ONLY, "e.csv")))
            imported(client, FIRST, "first.csv")
        seen[-1] += (shop_status(tmp_path),)
    assert seen[0] == seen[1] == seen[2]
    assert seen[0][1:3] == (0, 1)

