"""Review finding 8: a Barclaycard statement with two cards keeps each card's bookings on its own
account, whatever the row order.

The pre-upgrade database (fixtures/pre_multi_card.sql) was written by the parser just before this
fix, which cached a table's account by IBAN alone, by importing SINGLE and TWO_CARDS below
and then giving a card-1234 purchase a note and a tag. That parser put all of TWO_CARDS on card
9876; the upgraded app must move the 1234 bookings to their own card when the file comes again."""
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.app.csv_import import parse_csv
from backend.app.main import create_app
from backend.tests.test_api import TEST_HOSTS, upload
from backend.tests.test_review_currency_identity import bookings, imported, previewed, restore

FIXTURES = Path(__file__).parent / "fixtures"
HEADER = ("Referenznummer;Buchungsdatum;Buchungsdatum;Betrag;Beschreibung;Typ;Status;Kartennummer;Originalbetrag;"
          "Mögliche Zahlpläne;Land;Karteninhaber;Kartennetzwerk;Kontaktlose Bezahlung;Details")


def statement(*purchases: tuple[str, str, str, str]) -> bytes:
    """A Barclaycard sheet saved as CSV; each purchase is (card's last four, day, amount, merchant)."""
    rows = [f"{index};{day};{day};{amount} €;{merchant};Belastung;Berechnet;4321 XXXX XXXX {card};{amount} €;;DE;"
            f"Max Mustermann;Visa;Nein;{merchant}" for index, (card, day, amount, merchant) in enumerate(purchases)]
    return ("\r\n".join([HEADER, *rows]) + "\r\n").encode()


# Card 9876 first, the two cards interleaved, and each card buying one thing twice on one day.
PURCHASES = [("9876", "05.03.2025", "-29,99", "AMAZON EU SARL"), ("1234", "05.03.2025", "-4,50", "BAKERY"),
             ("1234", "05.03.2025", "-4,50", "BAKERY"), ("9876", "06.03.2025", "-12,00", "CINEMA"),
             ("9876", "06.03.2025", "-12,00", "CINEMA"), ("1234", "07.03.2025", "-60,00", "TRAIN")]
TWO_CARDS = statement(*PURCHASES)
SINGLE = statement(("5555", "01.02.2025", "-9,99", "STREAMING"), ("5555", "02.02.2025", "-15,00", "BOOKS"))
EXPECTED = {"card:barclaycard:9876": (3, -5399), "card:barclaycard:1234": (3, -6900)}


def per_account(client: TestClient) -> dict[str, tuple[int, int]]:
    totals: dict[str, list[int]] = {}
    for item in client.get("/api/transactions").json():
        entry = totals.setdefault(item["account_iban"], [0, 0])
        entry[0] += 1
        entry[1] += item["amount_cents"]
    return {key: tuple(value) for key, value in totals.items()}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


@pytest.fixture
def upgraded(tmp_path):
    restore((FIXTURES / "pre_multi_card.sql").read_text(encoding="utf-8"), tmp_path)
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


@pytest.mark.parametrize("purchases", [PURCHASES, PURCHASES[::-1]], ids=["9876-first", "1234-first"])
def test_each_card_keeps_its_own_bookings(client, purchases):
    content = statement(*purchases)
    result = parse_csv(content)
    assert Counter(row.account_iban for row in result.rows) == {key: count for key, (count, _) in EXPECTED.items()}
    preview = client.post("/api/imports/preview", json=upload(content)).json()
    assert sorted(account["key"] for account in preview["accounts"]) == sorted(EXPECTED)
    assert sorted(account["name"] for account in preview["accounts"]) == ["Barclaycard Kreditkarte ••1234",
                                                                          "Barclaycard Kreditkarte ••9876"]
    assert imported(client, content, "cards.csv") == 6
    assert per_account(client) == EXPECTED
    assert imported(client, content, "cards.csv") == 0


def test_the_same_purchase_on_both_cards_is_two_bookings(client):
    both = statement(("9876", "05.03.2025", "-4,50", "BAKERY"), ("1234", "05.03.2025", "-4,50", "BAKERY"))
    assert imported(client, both, "both.csv") == 2
    assert per_account(client) == {"card:barclaycard:9876": (1, -450), "card:barclaycard:1234": (1, -450)}


def test_a_single_card_statement_imported_before_keeps_its_account(upgraded):
    before = bookings(upgraded)
    assert previewed(upgraded, SINGLE, "single.csv") == 0
    assert imported(upgraded, SINGLE, "single.csv") == 0
    assert bookings(upgraded) == before
    assert per_account(upgraded)["card:barclaycard:5555"] == (2, -2499)


def test_a_two_card_statement_imported_before_moves_to_its_cards(upgraded):
    before = {item[0]: item for item in bookings(upgraded)}
    assert per_account(upgraded)["card:barclaycard:9876"] == (6, -12299)
    assert previewed(upgraded, TWO_CARDS, "cards.csv") == 0
    assert imported(upgraded, TWO_CARDS, "cards.csv") == 0
    assert per_account(upgraded) == {**EXPECTED, "card:barclaycard:5555": (2, -2499)}
    # The same rows, ids, notes and tags; only the 1234 purchases changed account.
    after = {item[0]: item for item in bookings(upgraded)}
    assert after == before
    noted = next(item for item in upgraded.get("/api/transactions").json() if item["note"])
    assert (noted["account_iban"], noted["note"], noted["tags"]) == ("card:barclaycard:1234", "second card", ["kids"])
    accounts = {item["key"]: item["transactions"] for item in upgraded.get("/api/accounts").json()}
    assert accounts == {"card:barclaycard:9876": 3, "card:barclaycard:1234": 3, "card:barclaycard:5555": 2}
    assert imported(upgraded, TWO_CARDS, "cards.csv") == 0
    assert imported(upgraded, statement(*PURCHASES[::-1]), "reversed.csv") == 0
