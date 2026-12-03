"""When a reimport moves an account's bookings to the account of its own CSV layout, the
owner's name and kind for the account, its recurring statuses and the views that chose it go along.

The earlier version stored every assigned layout without an IBAN under "account:generic"; the tests
recreate such a store by importing with the per-layout key switched off. The exports are synthetic."""
import base64

from fastapi.testclient import TestClient
import pytest

from backend.app import main

GENERIC = "account:generic"
STREAMLY = "Tag;Wer;Wert\n" + "".join(f"15.{month:02d}.2025;Streamly;-12,00\n" for month in range(1, 7))
STREAMLY_COLUMNS = {"booking_date": "Tag", "amount": "Wert", "counterparty": "Wer"}
BANK_B = "When;Who;Sum\n03.01.2025;Shell;-50,00\n"
BANK_B_COLUMNS = {"booking_date": "When", "amount": "Sum", "counterparty": "Who"}


def upload(text: str, columns: dict) -> dict:
    return {"file_name": "export.csv", "content_base64": base64.b64encode(text.encode()).decode(),
            "mapping": {"columns": columns}}


@pytest.fixture
def client(tmp_path):
    return TestClient(main.create_app(tmp_path / "data", allowed_hosts=("testserver",)))


def accounts(client) -> dict[str, dict]:
    return {account["key"]: account for account in client.get("/api/accounts").json()}


def import_before_layout_keys(client, monkeypatch, *files):
    with monkeypatch.context() as earlier:
        earlier.setattr("backend.app.csv_mapping.account_key", lambda layout: "")  # the version before
        for text, columns in files:
            assert client.post("/api/imports", json=upload(text, columns)).status_code == 200


def series(client, account: str) -> dict:
    found = client.get("/api/recurring", params={"account": account}).json()
    assert len(found) == 1
    return found[0]


def ignore_streamly(client):
    key = series(client, GENERIC)["key"]
    body = {"key": key, "status": "ignored", "account": GENERIC}
    assert client.put("/api/recurring/status", json=body).status_code == 204
    assert series(client, GENERIC)["status"] == "ignored"  # the premise


def reimport(client) -> str:
    """Import the Streamly file again; the key of the account its bookings now live in."""
    assert client.post("/api/imports", json=upload(STREAMLY, STREAMLY_COLUMNS)).json()["rows_new"] == 0
    keys = {row["account_iban"] for row in client.get("/api/transactions").json() if row["counterparty"] == "Streamly"}
    assert len(keys) == 1 and GENERIC not in keys
    return keys.pop()


def test_the_owners_name_kind_and_ignored_status_move_with_the_bookings(client, monkeypatch):
    import_before_layout_keys(client, monkeypatch, (STREAMLY, STREAMLY_COLUMNS))
    client.put("/api/accounts", json={"key": GENERIC, "name": "My bank", "kind": "savings"})
    ignore_streamly(client)
    moved = reimport(client)
    found = accounts(client)
    assert list(found) == [moved]
    assert (found[moved]["name"], found[moved]["kind"]) == ("My bank", "savings")
    assert found[moved]["moved_from"] == [GENERIC]
    assert series(client, moved)["status"] == "ignored"


def test_an_account_the_owner_never_renamed_takes_the_name_of_its_layout(client, monkeypatch):
    import_before_layout_keys(client, monkeypatch, (STREAMLY, STREAMLY_COLUMNS))
    default = accounts(client)[GENERIC]["name"]
    moved = reimport(client)
    assert accounts(client)[moved]["name"] == f"{default} ••{moved[-4:]}"


def test_a_shared_account_keeps_its_name_and_status_and_lends_only_the_status_to_the_moved_one(client, monkeypatch):
    import_before_layout_keys(client, monkeypatch, (STREAMLY, STREAMLY_COLUMNS), (BANK_B, BANK_B_COLUMNS))
    default = accounts(client)[GENERIC]["name"]
    client.put("/api/accounts", json={"key": GENERIC, "name": "My bank", "kind": "checking"})
    ignore_streamly(client)
    moved = reimport(client)
    found = accounts(client)
    assert GENERIC in found  # bank B's booking still lives there
    # Split, not replaced: two accounts named "My bank" would hide which is which.
    assert (found[GENERIC]["name"], found[moved]["name"]) == ("My bank", f"{default} ••{moved[-4:]}")
    statuses = client.get("/api/recurring").json()  # the All-accounts view keeps no status of its own
    assert [item["status"] for item in statuses] == ["auto"]
    assert series(client, moved)["status"] == "ignored"


def test_the_moved_account_keeps_a_name_the_owner_gives_it_later(client, monkeypatch):
    import_before_layout_keys(client, monkeypatch, (STREAMLY, STREAMLY_COLUMNS))
    client.put("/api/accounts", json={"key": GENERIC, "name": "Old name", "kind": "checking"})
    moved = reimport(client)
    client.put("/api/accounts", json={"key": moved, "name": "New name", "kind": "checking"})
    assert reimport(client) == moved
    assert accounts(client)[moved]["name"] == "New name"
