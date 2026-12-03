"""The CSV column assignment: a semicolon file whose comma-rich purpose comes before the
date still offers its real columns, and its saved assignment is found again. The exports are synthetic."""
import base64

from fastapi.testclient import TestClient
import pytest

from backend.app import main
from backend.app.csv_mapping import Assignment, layout_of, parse_mapped

# More commas than semicolons, and the purpose first: split at the comma, the first data row is all names.
PURPOSE_FIRST = ("Beschreibung;Tag;Wert;Waehrung\n"
                 "REWE, Berlin, DE, Filiale 3, Kasse 2;03.01.2025;-12,34;EUR\n"
                 "Miete, Januar, 2025, Whg 4, links;04.01.2025;-800,00;EUR\n"
                 "Lohn, Firma, GmbH, Januar, netto;05.01.2025;2.000,00;EUR\n").encode()
PURPOSE_FIRST_COLUMNS = {"booking_date": "Tag", "amount": "Wert", "purpose": "Beschreibung"}


def upload(content: bytes, columns: dict | None = None, name: str = "export.csv") -> dict:
    return {"file_name": name, "content_base64": base64.b64encode(content).decode(),
            **({"mapping": {"columns": columns}} if columns else {})}


@pytest.fixture
def client(tmp_path):
    return TestClient(main.create_app(tmp_path / "data", allowed_hosts=("testserver",)))


def test_the_premise_the_file_holds_more_commas_than_semicolons():
    assert PURPOSE_FIRST.count(b",") > PURPOSE_FIRST.count(b";")


def test_a_semicolon_file_with_the_purpose_first_offers_its_real_columns():
    layout = layout_of(PURPOSE_FIRST)
    assert [column.name for column in layout.columns] == ["Beschreibung", "Tag", "Wert", "Waehrung"]
    assert layout.columns[0].examples[0] == "REWE, Berlin, DE, Filiale 3, Kasse 2"


def test_the_offered_layout_and_the_import_share_one_key():
    result = parse_mapped(PURPOSE_FIRST, "x.csv", Assignment(PURPOSE_FIRST_COLUMNS))
    assert len(result.rows) == 3
    assert [row.amount_cents for row in result.rows] == [-1234, -80000, 200000]
    assert layout_of(PURPOSE_FIRST).key == result.layout


def test_the_saved_assignment_of_such_a_file_is_found_again(client):
    assert client.post("/api/imports", json=upload(PURPOSE_FIRST, PURPOSE_FIRST_COLUMNS)).status_code == 200
    body = client.post("/api/imports/layout", json=upload(PURPOSE_FIRST)).json()
    assert [column["name"] for column in body["columns"]] == ["Beschreibung", "Tag", "Wert", "Waehrung"]
    assert body["saved"]["columns"] == PURPOSE_FIRST_COLUMNS


def test_a_comma_file_whose_first_cells_hold_semicolons_still_reads_at_the_comma():
    content = (b"Details,Date,Amount\nRent; January; flat 4; left; door 2,03.01.2025,-800.00\n"
               b"Pay; GmbH; January; net; bonus,04.01.2025,2000.00\n")
    assert content.count(b";") > content.count(b",")  # the premise: the semicolon is tried first
    assert [column.name for column in layout_of(content).columns] == ["Details", "Date", "Amount"]
