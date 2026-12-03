"""A recurring status chosen in one account's view stays with that account's series."""
from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.tests.test_review_recurring_figures import GIRO_A, GIRO_B, TEST_HOSTS, load, monthly, series_of


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


def put(client, series, status, account=""):
    body = {"key": series["key"], "status": status, "account": account}
    assert client.put("/api/recurring/status", json=body).status_code == 204


def statuses(client):
    """The status of the merchant's series in the All view and in each account's view."""
    return tuple(series_of(client, **params)[0]["status"] for params in ({}, {"account": GIRO_A}, {"account": GIRO_B}))


def merchant_from_both_accounts(client):
    # The accounts pay in alternate months: each is a bimonthly series, together one monthly series.
    load(client, monthly("Streamly", -1200, "EUR", GIRO_A, months=(1, 3, 5)) + monthly("Streamly", -1200, "EUR", GIRO_B, months=(2, 4, 6)))


def test_ignore_in_one_accounts_view_leaves_the_all_view_and_the_other_account_alone(client):
    merchant_from_both_accounts(client)
    put(client, series_of(client, account=GIRO_A)[0], "ignored", GIRO_A)
    assert statuses(client) == ("auto", "ignored", "auto")


def test_ignore_in_the_all_view_does_not_change_an_account_view(client):
    merchant_from_both_accounts(client)
    put(client, series_of(client)[0], "ignored")
    assert statuses(client) == ("ignored", "auto", "auto")


def test_handing_a_status_back_in_one_account_keeps_the_other_accounts_choice(client):
    merchant_from_both_accounts(client)
    put(client, series_of(client, account=GIRO_A)[0], "ignored", GIRO_A)
    put(client, series_of(client, account=GIRO_B)[0], "confirmed", GIRO_B)
    put(client, series_of(client, account=GIRO_A)[0], "auto", GIRO_A)
    assert statuses(client) == ("auto", "auto", "confirmed")
