"""A reimport finds the bookings the earlier version stored for an assigned layout under
"account:generic:<section>", and each assigned card layout is an account of its own. The earlier version
is recreated by switching the per-layout key off, which for these files gives the keys of the parser at
commit b0c2c26 (`git show b0c2c26:backend/app/csv_import.py`, account_for).
The exports are synthetic."""
import base64
from dataclasses import replace

from fastapi.testclient import TestClient
import pytest

from backend.app import main
from backend.app.bank_profiles import GENERIC
from backend.app.csv_import import account_for
from backend.app.csv_mapping import account_key

GIRO = "Umsätze Girokonto\n\nTag;Wer;Wert\n03.01.2025;REWE;-12,34\n04.01.2025;Miete;-800,00\n"
GIRO_COLUMNS = {"booking_date": "Tag", "amount": "Wert", "counterparty": "Wer"}
CARD_A = "Kreditkarte Gold\n\nTag;Wer;Wert\n03.01.2025;Shell;-50,00\n"
CARD_B = "Kreditkarte Gold\n\nWhen;Who;Sum\n05.01.2025;Hotel;-90,00\n"
CARD_B_COLUMNS = {"booking_date": "When", "amount": "Sum", "counterparty": "Who"}


def upload(text: str, columns: dict) -> dict:
    return {"file_name": "export.csv", "content_base64": base64.b64encode(text.encode()).decode(),
            "mapping": {"columns": columns}}


@pytest.fixture
def client(tmp_path):
    return TestClient(main.create_app(tmp_path / "data", allowed_hosts=("testserver",)))


def keys_of(client) -> list[str]:
    return sorted(account["key"] for account in client.get("/api/accounts").json())


def import_before_layout_keys(client, monkeypatch, *files):
    with monkeypatch.context() as earlier:
        earlier.setattr("backend.app.csv_mapping.account_key", lambda layout: "")  # the version before
        for text, columns in files:
            assert client.post("/api/imports", json=upload(text, columns)).status_code == 200


def by_account(client) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for row in client.get("/api/transactions").json():
        found.setdefault(row["account_iban"], []).append(row["counterparty"])
    return {key: sorted(names) for key, names in found.items()}


def test_the_earlier_key_names_the_section_as_the_earlier_parser_did():
    preamble = [["Umsätze Girokonto"]]
    earlier = account_for(GENERIC, {}, preamble, "x.csv", [])
    assert earlier.key == "account:generic:girokonto"  # the premise: the parser before the per-layout key
    now = account_for(replace(GENERIC, account_key=account_key("tag|wer|wert")), {}, preamble, "x.csv", [])
    assert now.earlier_key == earlier.key


def test_a_reimport_moves_the_bookings_of_a_generic_section_account_instead_of_doubling_them(client, monkeypatch):
    import_before_layout_keys(client, monkeypatch, (GIRO, GIRO_COLUMNS))
    assert keys_of(client) == ["account:generic:girokonto"]
    assert client.post("/api/imports", json=upload(GIRO, GIRO_COLUMNS)).json()["rows_new"] == 0
    moved = by_account(client)
    assert list(moved.values()) == [["Miete", "REWE"]]
    assert keys_of(client) == list(moved)
    assert ":" not in next(iter(moved))  # the file's own account, not a generic one


def test_two_card_layouts_are_two_accounts(client):
    for text, columns in ((CARD_A, GIRO_COLUMNS), (CARD_B, CARD_B_COLUMNS), (CARD_A, GIRO_COLUMNS)):
        assert client.post("/api/imports", json=upload(text, columns)).status_code == 200
    accounts = client.get("/api/accounts").json()
    assert len(accounts) == 2 and "card:generic" not in {account["key"] for account in accounts}
    assert {account["kind"] for account in accounts} == {"credit_card"}
    assert len({account["name"] for account in accounts}) == 2
    assert sorted(by_account(client).values()) == [["Hotel"], ["Shell"]]  # the second import of A added nothing


def test_a_reimport_moves_a_card_layout_out_of_the_shared_card_account(client, monkeypatch):
    import_before_layout_keys(client, monkeypatch, (CARD_A, GIRO_COLUMNS), (CARD_B, CARD_B_COLUMNS))
    assert keys_of(client) == ["card:generic"]
    assert client.post("/api/imports", json=upload(CARD_A, GIRO_COLUMNS)).json()["rows_new"] == 0
    found = by_account(client)
    assert found.pop("card:generic") == ["Hotel"]  # card B's booking stays until its own file comes again
    assert list(found.values()) == [["Shell"]]
