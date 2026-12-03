"""The CSV column assignment: a semicolon file with comma-rich cells offers its real
columns, and each assigned layout without an IBAN is an account of its own. The exports are synthetic."""
import base64

from fastapi.testclient import TestClient
import pytest

from backend.app import main
from backend.app.csv_mapping import Assignment, layout_key, layout_of, parse_mapped

# More commas than semicolons in the file: a plain character count would pick the comma.
COMMA_RICH = ("Tag;Beschreibung;Wert\n03.01.2025;REWE, Berlin, DE;-12,34\n04.01.2025;Miete, Januar, 2025;-800,00\n"
              "05.01.2025;Lohn, Firma, GmbH;2.000,00\n").encode()
COMMA_RICH_MAPPING = {"columns": {"booking_date": "Tag", "amount": "Wert", "purpose": "Beschreibung"}}
BANK_A = "Tag;Wer;Wert\n03.01.2025;REWE;-12,34\n04.01.2025;Miete;-800,00\n"
BANK_A_COLUMNS = {"booking_date": "Tag", "amount": "Wert", "counterparty": "Wer"}
BANK_B = "When;Who;Sum\n03.01.2025;Shell;-50,00\n"
BANK_B_COLUMNS = {"booking_date": "When", "amount": "Sum", "counterparty": "Who"}


def upload(text: str | bytes, columns: dict | None = None, name: str = "export.csv") -> dict:
    content = text if isinstance(text, bytes) else text.encode()
    return {"file_name": name, "content_base64": base64.b64encode(content).decode(),
            **({"mapping": {"columns": columns}} if columns else {})}


@pytest.fixture
def client(tmp_path):
    return TestClient(main.create_app(tmp_path / "data", allowed_hosts=("testserver",)))


def accounts(client) -> dict[str, str]:
    return {account["key"]: account["name"] for account in client.get("/api/accounts").json()}


def test_a_comma_rich_semicolon_file_offers_its_real_columns():
    layout = layout_of(COMMA_RICH)
    assert [column.name for column in layout.columns] == ["Tag", "Beschreibung", "Wert"]
    assert layout.columns[1].examples[0] == "REWE, Berlin, DE"
    # The key a saved assignment is found by is the one the import stores it under.
    assert layout.key == parse_mapped(COMMA_RICH, "x.csv", Assignment(COMMA_RICH_MAPPING["columns"])).layout


def test_a_comma_rich_semicolon_file_finds_the_assignment_saved_by_its_import(client):
    assert client.post("/api/imports", json=upload(COMMA_RICH, COMMA_RICH_MAPPING["columns"])).status_code == 200
    body = client.post("/api/imports/layout", json=upload(COMMA_RICH)).json()
    assert [column["name"] for column in body["columns"]] == ["Tag", "Beschreibung", "Wert"]
    assert body["saved"]["columns"] == COMMA_RICH_MAPPING["columns"]


def test_a_comma_file_with_a_semicolon_in_a_cell_still_reads_at_the_comma():
    content = b"Date,Details,Amount\n03.01.2025,Rent; January,-800.00\n04.01.2025,Pay; GmbH,2000.00\n"
    assert [column.name for column in layout_of(content).columns] == ["Date", "Details", "Amount"]


def test_two_banks_without_an_iban_are_two_accounts_and_a_reimport_stays_in_its_own(client):
    for text, columns in ((BANK_A, BANK_A_COLUMNS), (BANK_B, BANK_B_COLUMNS), (BANK_A, BANK_A_COLUMNS)):
        assert client.post("/api/imports", json=upload(text, columns)).status_code == 200
    found = accounts(client)
    assert len(found) == 2 and "account:generic" not in found
    rows = client.get("/api/transactions").json()
    per_account = {key: sum(1 for row in rows if row["account_iban"] == key) for key in found}
    assert sorted(per_account.values()) == [1, 2]  # the second import of bank A added nothing


def test_the_account_key_of_a_layout_ignores_the_column_order_and_holds_no_colon(client):
    reordered = "Wert;Tag;Wer\n-12,34;03.01.2025;REWE\n"
    client.post("/api/imports", json=upload(BANK_A, BANK_A_COLUMNS))
    client.post("/api/imports", json=upload(reordered, BANK_A_COLUMNS))
    found = accounts(client)
    assert len(found) == 1
    key = next(iter(found))
    # A "|" would end the account part of a scoped recurring key early; recurring.scope_of reads colons
    # (test_review2_recurring_scope), and the key keeps none so it stays apart from "account:generic:...".
    assert ":" not in key and "|" not in key


def test_a_file_that_names_its_iban_keeps_that_account():
    from backend.app.csv_import import preamble_iban
    text = "IBAN: DE02120300000000202051\nTag;Wer;Wert\n03.01.2025;REWE;-12,34\n"
    assert preamble_iban([["IBAN: DE02120300000000202051"]], "x.csv")  # the premise: the preamble names one
    result = parse_mapped(text.encode(), "x.csv", Assignment(BANK_A_COLUMNS))
    assert [account.key for account in result.accounts] == ["DE02120300000000202051"]


def test_an_account_name_tells_layouts_apart_and_is_renamable(client):
    client.post("/api/imports", json=upload(BANK_A, BANK_A_COLUMNS))
    client.post("/api/imports", json=upload(BANK_B, BANK_B_COLUMNS))
    names = accounts(client)
    assert len(set(names.values())) == 2
    key = next(iter(names))
    assert client.put("/api/accounts", json={"key": key, "name": "Bank A", "kind": "checking"}).status_code == 200
    assert accounts(client)[key] == "Bank A"
    client.post("/api/imports", json=upload(BANK_A, BANK_A_COLUMNS))
    client.post("/api/imports", json=upload(BANK_B, BANK_B_COLUMNS))
    assert accounts(client)[key] == "Bank A"  # a later import keeps the owner's name


def test_bookings_stored_under_the_shared_account_stay_readable_and_a_reimport_moves_only_its_own(client, monkeypatch):
    with monkeypatch.context() as earlier:
        earlier.setattr("backend.app.csv_mapping.account_key", lambda layout: "")  # the version before
        for text, columns in ((BANK_A, BANK_A_COLUMNS), (BANK_B, BANK_B_COLUMNS)):
            client.post("/api/imports", json=upload(text, columns))
    assert list(accounts(client)) == ["account:generic"]
    assert len(client.get("/api/transactions").json()) == 3
    assert client.post("/api/imports", json=upload(BANK_A, BANK_A_COLUMNS)).json()["rows_new"] == 0
    rows = client.get("/api/transactions").json()
    assert len(rows) == 3  # nothing doubled
    by_account = {}
    for row in rows:
        by_account.setdefault(row["account_iban"], []).append(row["counterparty"])
    assert sorted(map(sorted, by_account.values())) == [["Miete", "REWE"], ["Shell"]]
    assert "account:generic" in accounts(client)  # bank B's booking still lives there


def test_the_layout_key_is_what_the_account_derives_from():
    assert layout_key(["Tag", "Wer", "Wert"]) == layout_key(["Wert", "Tag", "Wer"])
