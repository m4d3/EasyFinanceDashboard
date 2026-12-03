"""Fourth review: a reimport that moves bookings to another account carries the owner's name and kind
only when the old account was replaced, not split; and the import preview names each account as the
import will store it. The exports and databases are synthetic."""
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.app.main import create_app
from backend.tests import test_review3_account_moves as generic
from backend.tests.test_api import TEST_HOSTS, upload
from backend.tests.test_review_currency_identity import restore
from backend.tests.test_review_multi_card import FIXTURES, TWO_CARDS

FIRST_CARD, SECOND_CARD = "card:barclaycard:9876", "card:barclaycard:1234"
client = generic.client  # a fresh store, for the per-layout account tests


def streamly(months: range) -> str:
    return "Tag;Wer;Wert\n" + "".join(f"15.{month:02d}.2025;Streamly;-12,00\n" for month in months)


@pytest.fixture
def upgraded(tmp_path: Path):
    """The store the parser before the multi-card fix left: both cards' bookings under card 9876."""
    restore((FIXTURES / "pre_multi_card.sql").read_text(encoding="utf-8"), tmp_path)
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as test_client:
        yield test_client


def accounts(client: TestClient) -> dict[str, dict]:
    return {account["key"]: account for account in client.get("/api/accounts").json()}


def test_a_card_the_statement_splits_off_keeps_its_own_name(upgraded):
    upgraded.put("/api/accounts", json={"key": FIRST_CARD, "name": "Anna's card", "kind": "credit_card"})
    assert upgraded.post("/api/imports", json=upload(TWO_CARDS, "two.csv")).status_code == 200
    found = accounts(upgraded)
    assert found[SECOND_CARD]["moved_from"] == [FIRST_CARD]  # the premise: card 1234's bookings moved
    assert found[FIRST_CARD]["transactions"] == found[SECOND_CARD]["transactions"] == 3
    assert found[FIRST_CARD]["name"] == "Anna's card"
    assert found[SECOND_CARD]["name"] == "Barclaycard Kreditkarte ••1234"


def previewed_and_stored(client: TestClient, body: dict) -> tuple[dict, dict]:
    """Each previewed account's (name, kind), before and after importing `body`."""
    response = client.post("/api/imports/preview", json=body)
    assert response.status_code == 200, response.text
    shown = {account["key"]: (account["name"], account["kind"]) for account in response.json()["accounts"]}
    assert client.post("/api/imports", json=body).status_code == 200
    stored = {key: (account["name"], account["kind"]) for key, account in accounts(client).items() if key in shown}
    return shown, stored


def test_the_preview_names_a_replacing_account_as_the_import_stores_it(client, monkeypatch):
    generic.import_before_layout_keys(client, monkeypatch, (streamly(range(1, 7)), generic.STREAMLY_COLUMNS))
    client.put("/api/accounts", json={"key": generic.GENERIC, "name": "My bank", "kind": "savings"})
    shown, stored = previewed_and_stored(client, generic.upload(streamly(range(1, 7)), generic.STREAMLY_COLUMNS))
    assert list(shown.values()) == [("My bank", "savings")]
    assert shown == stored


def test_the_preview_names_a_split_off_account_as_the_import_stores_it(client, monkeypatch):
    # The reviewer's partial overlap: January to June stored, April to September imported, so January to
    # March stay in the shared account and the new account keeps its file's name.
    generic.import_before_layout_keys(client, monkeypatch, (streamly(range(1, 7)), generic.STREAMLY_COLUMNS))
    client.put("/api/accounts", json={"key": generic.GENERIC, "name": "My bank", "kind": "savings"})
    shown, stored = previewed_and_stored(client, generic.upload(streamly(range(4, 10)), generic.STREAMLY_COLUMNS))
    assert [name for name, _ in shown.values()] != ["My bank"]
    assert shown == stored


def test_the_preview_names_each_card_as_the_import_stores_it(upgraded):
    upgraded.put("/api/accounts", json={"key": FIRST_CARD, "name": "Anna's card", "kind": "credit_card"})
    shown, stored = previewed_and_stored(upgraded, upload(TWO_CARDS, "two.csv"))
    assert shown[FIRST_CARD][0] == "Anna's card"
    assert shown == stored
