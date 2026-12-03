"""A booking stored with its currency cell as written ('€', 'eur',
'usd') is recognised when its file comes again, and is stored as EUR or USD from then on.

fixtures/pre_currency_text.sql was written by the parser at b0c2c26, which stored the cell as written
and hashed no currency, by importing the three files below and giving the Shop A booking a note.
fixtures/v1_currency_text.sql is that database after the first version of the currency identity
step (204ca5f), which hashed '€' as a currency of its own; both must reach the same state."""
from contextlib import closing
from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.app.paths import DATABASE_NAME
from backend.tests.test_api import TEST_HOSTS
from backend.tests.test_review_currency_identity import bookings, imported, previewed, restore

FIXTURES = Path(__file__).parent / "fixtures"
GIRO = "Buchungstag;Empfänger;Verwendungszweck;Betrag;Währung"
BREAD = ("05.03.2025", "Bakery", "Bread", "-3,50")


def giro(*rows: tuple[str, ...]) -> bytes:
    """A headed export with no account column; each row is (day, payee, purpose, amount, currency)."""
    return ("\r\n".join([GIRO, *(";".join(row) for row in rows)]) + "\r\n").encode()


# Two Bakery bookings spelled '€' and a third spelled 'EUR' in a later export of the same day.
FILES = {
    "euro.csv": giro(("01.03.2025", "Shop A", "Order 1", "-12,00", "€"), ("02.03.2025", "Shop B", "Order 2", "-5,00", "€"),
                     (*BREAD, "€"), (*BREAD, "€")),
    "lower.csv": giro(("03.03.2025", "Shop C", "Order 3", "-7,00", "eur"), ("04.03.2025", "Shop D", "Order 4", "-9,00", "usd")),
    "upper.csv": giro((*BREAD, "EUR"), (*BREAD, "EUR"), (*BREAD, "EUR")),
}


def fingerprints(folder: Path) -> dict[int, str]:
    with closing(sqlite3.connect(folder / DATABASE_NAME)) as db:
        return dict(db.execute("SELECT id, fingerprint FROM transactions"))


@pytest.fixture(params=["pre_currency_text.sql", "v1_currency_text.sql"], ids=["legacy", "first-version"])
def upgraded(request, tmp_path):
    restore((FIXTURES / request.param).read_text(encoding="utf-8"), tmp_path)
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
        yield client


def test_every_spelling_reimports_as_the_booking_it_is(upgraded):
    before = bookings(upgraded)
    assert len(before) == 7
    for name, content in FILES.items():
        assert previewed(upgraded, content, name) == 0, name
        assert imported(upgraded, content, name) == 0, name
    assert bookings(upgraded) == before
    noted = next(item for item in before if item[5])
    assert noted[2:6] == ("Shop A", -1200, "EUR", "receipt kept")


def test_the_stored_currency_is_the_code(upgraded):
    currencies = {item[2]: item[4] for item in bookings(upgraded)}
    assert currencies == {"Shop A": "EUR", "Shop B": "EUR", "Bakery": "EUR", "Shop C": "EUR", "Shop D": "USD"}


@pytest.mark.parametrize("dump", ["pre_currency_text.sql", "v1_currency_text.sql"], ids=["legacy", "first-version"])
def test_reopening_the_upgraded_database_changes_nothing(tmp_path, dump):
    restore((FIXTURES / dump).read_text(encoding="utf-8"), tmp_path)
    seen = []
    for _ in range(3):
        with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
            seen.append((bookings(client), previewed(client, FILES["upper.csv"], "upper.csv")))
        seen[-1] += (fingerprints(tmp_path),)
    assert seen[0] == seen[1] == seen[2]
    assert seen[0][1] == 0
