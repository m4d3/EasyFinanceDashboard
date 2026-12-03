"""Review 2: a recurring status chosen in a card, PayPal or CAMT account's view stays in that view.

Account keys such as `card:barclaycard:1234`, `wallet:paypal` and `account:camt:<id>` hold colons, so
`recurring.scope_of` once read the scoped key `card:barclaycard:1234|n:streamly:out:bimonthly` as the
All-accounts scope."""
from fastapi.testclient import TestClient
import pytest

from backend.app import recurring
from backend.app.main import create_app
from backend.tests.test_api import TEST_HOSTS, upload
from backend.tests.test_review_multi_card import statement
from backend.tests.test_review_recurring_figures import GIRO_A, series_of

CARD_A = "card:barclaycard:1234"
CARD_B = "card:barclaycard:9876"


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


@pytest.mark.parametrize("account", [GIRO_A, CARD_A, "wallet:paypal", "account:generic", "account:camt:123",
                                     "csv-d1d02da4", "card:csv-d1d02da4"])
def test_a_scoped_key_names_its_account_whatever_the_account_key_holds(account):
    assert recurring.scope_of(f"{account}|n:streamly:out:monthly") == account
    assert recurring.scope_of(f"{account}|m:CRED:MANDATE:out:monthly:12") == account


@pytest.mark.parametrize("key", ["n:streamly:out:monthly", "m:DE98ZZZ09999999999:REF-1:out:monthly:12",
                                 "i:DE02120300000000202051:in:yearly", "m:CRED:REF|1:out:monthly"])
def test_an_unscoped_key_reads_as_the_all_accounts_scope(key):
    assert recurring.scope_of(key) == ""


def put(client, series, status, account=""):
    body = {"key": series["key"], "status": status, "account": account}
    assert client.put("/api/recurring/status", json=body).status_code == 204


def statuses(client):
    """The merchant's series status in the All view and in each card's view."""
    return tuple(series_of(client, **params)[0]["status"] for params in ({}, {"account": CARD_A}, {"account": CARD_B}))


def streamly_on_two_cards(client):
    # The cards pay in alternate months: each is a bimonthly series, together one monthly series.
    purchases = [("1234" if month % 2 else "9876", f"15.{month:02d}.2025", "-12,00", "STREAMLY") for month in range(1, 7)]
    assert client.post("/api/imports", json=upload(statement(*purchases), "Barclaycard.csv")).status_code == 200


def test_ignore_in_a_card_view_leaves_the_all_view_and_the_other_card_alone(client):
    streamly_on_two_cards(client)
    put(client, series_of(client, account=CARD_A)[0], "ignored", CARD_A)
    assert statuses(client) == ("auto", "ignored", "auto")


def test_auto_in_the_all_view_keeps_a_cards_choice(client):
    streamly_on_two_cards(client)
    put(client, series_of(client, account=CARD_A)[0], "ignored", CARD_A)
    put(client, series_of(client)[0], "confirmed")
    put(client, series_of(client)[0], "auto")
    assert statuses(client) == ("auto", "ignored", "auto")
