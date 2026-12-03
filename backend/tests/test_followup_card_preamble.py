"""A two-card statement whose preamble names another card than its
first row is found again under the key the earlier parser gave it.

fixtures/pre_card_preamble.sql was written by the parser at b0c2c26 by importing STATEMENT below and
giving card 1234's purchase a note. That parser read the card from the preamble first, then the
row's cells, then the file name, so it stored both rows on the preamble's card 9876."""
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.app.csv_import import parse_csv
from backend.app.main import create_app
from backend.tests.test_api import TEST_HOSTS
from backend.tests.test_review_currency_identity import bookings, imported, previewed, restore
from backend.tests.test_review_multi_card import per_account, statement

FIXTURES = Path(__file__).parent / "fixtures"
PURCHASES = [("1234", "01.03.2025", "-1,00", "FIRST"), ("9876", "05.03.2025", "-4,50", "FEE")]
PREAMBLE = "Hauptkarte;4321 XXXX XXXX 9876\r\n\r\n"
STATEMENT = PREAMBLE.encode() + statement(*PURCHASES)


@pytest.fixture
def upgraded(tmp_path):
    restore((FIXTURES / "pre_card_preamble.sql").read_text(encoding="utf-8"), tmp_path)
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
        yield client


def test_a_statement_stored_under_its_preamble_card_moves_to_its_cards(upgraded):
    before = bookings(upgraded)
    assert per_account(upgraded) == {"card:barclaycard:9876": (2, -550)}
    assert previewed(upgraded, STATEMENT, "bc.csv") == 0
    assert imported(upgraded, STATEMENT, "bc.csv") == 0
    assert per_account(upgraded) == {"card:barclaycard:9876": (1, -450), "card:barclaycard:1234": (1, -100)}
    assert bookings(upgraded) == before
    noted = next(item for item in upgraded.get("/api/transactions").json() if item["note"])
    assert (noted["account_iban"], noted["note"]) == ("card:barclaycard:1234", "card 1234 first")
    assert imported(upgraded, STATEMENT, "bc.csv") == 0


@pytest.mark.parametrize(("content", "file_name", "earlier"), [
    (STATEMENT, "bc.csv", "card:barclaycard:9876"),
    # The first row's own card cell comes before the file name.
    (statement(*PURCHASES), "umsatz-4321XXXXXXXX5555.csv", "card:barclaycard:1234"),
], ids=["preamble", "file-name"])
def test_the_earlier_key_is_read_in_the_earlier_parser_order(content, file_name, earlier):
    accounts = parse_csv(content, file_name).accounts
    # The card that kept the earlier key has none of its own.
    assert {account.key: account.earlier_key for account in accounts} == {
        key: "" if key == earlier else earlier for key in ("card:barclaycard:1234", "card:barclaycard:9876")}
