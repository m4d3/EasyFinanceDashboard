"""Recurring series keep their booking currency and are detected per account scope."""
import base64
import csv
import io

from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.tests.sample_export import HEADER, money

TEST_HOSTS = ("testserver",)
GIRO_A = "DE02120300000000202051"
GIRO_B = "DE89370400440532013000"


def export_rows(rows):
    """A CSV export from (day, account, payee, cents, currency) rows; the payee is also the purpose."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(HEADER)
    for day, account, payee, cents, currency in rows:
        writer.writerow([account, account, "GENODEM1GLS", "Beispielbank eG", day, day, payee, "", "", "Lastschrift", payee,
                         money(cents), currency, "", "", "", "", ""])
    return buffer.getvalue().encode("utf-8")


def monthly(payee, cents, currency, account=GIRO_A, months=range(1, 7)):
    return [(f"15.{month:02d}.2025", account, payee, cents, currency) for month in months]


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


def load(client, rows):
    body = {"file_name": "Umsaetze.csv", "content_base64": base64.b64encode(export_rows(rows)).decode()}
    assert client.post("/api/imports", json=body).status_code == 200


def series_of(client, **params):
    return client.get("/api/recurring", params=params).json()


def test_a_usd_subscription_and_a_same_payee_eur_one_are_separate_series_in_their_own_currency(client):
    load(client, monthly("Streamly", -1200, "USD") + monthly("Streamly", -700, "EUR"))
    found = {item["currency"]: item for item in series_of(client)}
    assert sorted(found) == ["EUR", "USD"]
    assert (found["USD"]["typical_amount_cents"], found["EUR"]["typical_amount_cents"]) == (-1200, -700)
    assert found["USD"]["key"] != found["EUR"]["key"]
    assert not set(found["USD"]["transaction_ids"]) & set(found["EUR"]["transaction_ids"])


def test_a_saved_status_of_an_older_eur_series_still_applies(client):
    load(client, monthly("Streamly", -700, "EUR"))
    key = series_of(client)[0]["key"]
    # Older versions keyed a series without its currency; a EUR series keeps exactly that key.
    assert key == "n:streamly:out:monthly"
    assert client.put("/api/recurring/status", json={"key": key, "status": "ignored"}).status_code == 204
    assert series_of(client)[0]["status"] == "ignored"


def alternating():
    """Six monthly payments to one merchant, alternating between two accounts with their own amounts."""
    return [(f"15.{month:02d}.2025", GIRO_A if month % 2 else GIRO_B, "Gymclub", -1000 if month % 2 else -2000, "EUR")
            for month in range(1, 7)]


def test_each_account_sees_only_its_own_payments_amount_and_cadence(client):
    load(client, alternating())
    everything = series_of(client)
    assert [(item["count"], item["cadence"]) for item in everything] == [(6, "monthly")]
    ids = {}
    for account, amount in ((GIRO_A, -1000), (GIRO_B, -2000)):
        scoped = series_of(client, account=account)
        assert [(item["count"], item["cadence"], item["typical_amount_cents"]) for item in scoped] == [(3, "bimonthly", amount)]
        ids[account] = set(scoped[0]["transaction_ids"])
    assert not ids[GIRO_A] & ids[GIRO_B]
    assert ids[GIRO_A] | ids[GIRO_B] == set(everything[0]["transaction_ids"])


def test_a_status_is_set_on_the_series_of_the_selected_account(client):
    load(client, alternating())
    key = series_of(client, account=GIRO_A)[0]["key"]
    body = {"key": key, "status": "ignored", "account": GIRO_A}
    assert client.put("/api/recurring/status", json=body).status_code == 204
    assert series_of(client, account=GIRO_A)[0]["status"] == "ignored"
    # The other account's slice of the same merchant has its own status; ignoring one must not ignore the other.
    other = series_of(client, account=GIRO_B)[0]
    assert (other["status"], other["key"] == key) == ("auto", False)
