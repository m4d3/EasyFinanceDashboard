"""On a two-card statement stored before the upgrade, the first card's
bookings do not claim the other card's stored rows.

fixtures/pre_card_order.sql was written by the parser at b0c2c26 by importing STATEMENT below and
giving card 9876's fee a note. That parser put every row on card 9876 and numbered the two
identical fees together, so the 1234 fee is stored as the first and the 9876 fee as the second."""
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.app.csv_import import parse_csv
from backend.app.main import create_app
from backend.app.paths import DATABASE_NAME
from backend.app.store import Store, move_bookings
from backend.tests.test_api import TEST_HOSTS
from backend.tests.test_review_currency_identity import bookings, imported, previewed, restore
from backend.tests.test_review_multi_card import per_account, statement

FIXTURES = Path(__file__).parent / "fixtures"
PURCHASES = [("9876", "01.03.2025", "-1,00", "FIRST"), ("1234", "05.03.2025", "-4,50", "FEE"),
             ("9876", "05.03.2025", "-4,50", "FEE"), ("1234", "07.03.2025", "-60,00", "TRAIN")]
STATEMENT = statement(*PURCHASES)
EXPECTED = {"card:barclaycard:9876": (2, -550), "card:barclaycard:1234": (2, -6450)}


@pytest.fixture
def upgraded(tmp_path):
    restore((FIXTURES / "pre_card_order.sql").read_text(encoding="utf-8"), tmp_path)
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
        yield client


def test_each_card_takes_back_its_own_stored_bookings(upgraded):
    before = bookings(upgraded)
    assert len(before) == 4
    assert previewed(upgraded, STATEMENT, "bc.csv") == 0
    assert imported(upgraded, STATEMENT, "bc.csv") == 0
    assert per_account(upgraded) == EXPECTED
    # The same rows, ids and note; the note stays on the fee card 9876 paid.
    assert bookings(upgraded) == before
    noted = next(item for item in upgraded.get("/api/transactions").json() if item["note"])
    assert (noted["account_iban"], noted["amount_cents"], noted["note"]) == ("card:barclaycard:9876", -450,
                                                                             "card 9876 fee")
    assert imported(upgraded, STATEMENT, "bc.csv") == 0
    assert imported(upgraded, statement(*PURCHASES[::-1]), "reversed.csv") == 0
    assert per_account(upgraded) == EXPECTED


def test_the_moves_succeed_in_any_order(tmp_path):
    # The 9876 fee takes the hash the 1234 fee leaves; moved first, it must not collide with it.
    restore((FIXTURES / "pre_card_order.sql").read_text(encoding="utf-8"), tmp_path)
    store = Store(tmp_path / DATABASE_NAME)
    try:
        parsed = parse_csv(STATEMENT)
        matches = store.match(parsed.rows, parsed.accounts)
        moves = [(match, row) for match, row in zip(matches, parsed.rows) if match and match.moves]
        assert len(moves) == 3
        with store.transaction() as db:
            move_bookings(db, moves[::-1])
        assert sorted(tuple(row) for row in store.query("SELECT id, account_iban FROM transactions")) == [
            (1, "card:barclaycard:9876"), (2, "card:barclaycard:1234"), (3, "card:barclaycard:9876"),
            (4, "card:barclaycard:1234")]
    finally:
        store.close()


def test_a_statement_imported_after_the_upgrade_keeps_its_bookings(tmp_path):
    # Three identical fees on the first card around one on the other: the earlier count would name
    # the first card's third fee where the upgraded parser stored its second.
    fees = statement(("9876", "05.03.2025", "-4,50", "FEE"), ("1234", "05.03.2025", "-4,50", "FEE"),
                     ("9876", "05.03.2025", "-4,50", "FEE"), ("9876", "05.03.2025", "-4,50", "FEE"))
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
        assert imported(client, fees, "fees.csv") == 4
        before = bookings(client)
        assert previewed(client, fees, "fees.csv") == 0
        assert imported(client, fees, "fees.csv") == 0
        assert bookings(client) == before
        assert per_account(client) == {"card:barclaycard:9876": (3, -1350), "card:barclaycard:1234": (1, -450)}


def test_a_card_exported_on_its_own_since_does_not_break_the_statement(upgraded):
    # Card 1234's own export stores its fee under its own key beside the joint one stored before.
    assert imported(upgraded, statement(PURCHASES[1]), "card-1234.csv") == 1
    assert imported(upgraded, STATEMENT, "bc.csv") == 0
    assert len(bookings(upgraded)) == 5
    assert imported(upgraded, STATEMENT, "bc.csv") == 0
