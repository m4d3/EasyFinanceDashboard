"""A CSV layout no bank profile recognises imports through the owner's column assignment (finance insights T07).

The export is synthetic. Its header names no column the generic aliases know, so the plain preview refuses
it; with an assignment it previews and imports like any other CSV, a second import adds nothing, the
assignment is saved in the database under the header's column names, and a reordered header still reads."""
import base64
from datetime import date
import hashlib
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.app import main
from backend.app.csv_import import parse_csv
from backend.app.csv_mapping import Assignment, date_order, layout_key, parse_mapped
from backend.app.store import Store
from backend.tests.sample_export import export

HEADER = "Posted;Value;Paid to;Details;Ccy"
ROWS = (
    "03.01.2025;-49,90;Stadtwerke Musterstadt;Abschlag Januar;EUR",
    "15.01.2025;2.500,00;Muster GmbH;Gehalt Januar;EUR",
    "20.01.2025;-12,00;Kiosk am Markt;Zeitung;",
)
MAPPING = {"columns": {"booking_date": "Posted", "amount": "Value", "counterparty": "Paid to",
                       "purpose": "Details", "currency": "Ccy"}}
FIXTURES = Path(__file__).parent / "fixtures"


def csv_bytes(header: str = HEADER, rows=ROWS) -> bytes:
    return ("\r\n".join([header, *rows]) + "\r\n").encode("utf-8")


def upload(content: bytes, mapping: dict | None = None, name: str = "unknown-bank.csv") -> dict:
    return {"file_name": name, "content_base64": base64.b64encode(content).decode(),
            **({"mapping": mapping} if mapping else {})}


def reorder(columns: list[int]) -> bytes:
    """The export with its columns in another order."""
    lines = [HEADER, *ROWS]
    return ("\r\n".join(";".join(line.split(";")[index] for index in columns) for line in lines) + "\r\n").encode()


@pytest.fixture
def client(tmp_path):
    return TestClient(main.create_app(tmp_path / "data", allowed_hosts=("testserver",)))


def test_the_plain_preview_refuses_the_layout_and_the_layout_route_lists_its_columns(client):
    refused = client.post("/api/imports/preview", json=upload(csv_bytes()))
    assert (refused.status_code, refused.json()["code"]) == (422, "header_missing")
    layout = client.post("/api/imports/layout", json=upload(csv_bytes()))
    assert layout.status_code == 200, layout.text
    body = layout.json()
    assert [column["name"] for column in body["columns"]] == ["Posted", "Value", "Paid to", "Details", "Ccy"]
    assert body["columns"][1]["examples"] == ["-49,90", "2.500,00", "-12,00"]
    assert body["saved"] is None


def test_the_layout_route_finds_the_header_below_a_preamble_and_suggests_known_names(client):
    content = b"Kontoauszug Musterbank\r\nZeitraum: 01.01.2025 - 31.01.2025\r\n" + \
        csv_bytes("Posted;Value;Empfaenger;Verwendungszweck;Ccy")
    body = client.post("/api/imports/layout", json=upload(content)).json()
    assert [column["name"] for column in body["columns"]][:2] == ["Posted", "Value"]
    assert body["suggested"] == {"counterparty": "Empfaenger", "purpose": "Verwendungszweck"}


def test_a_mapped_export_previews_and_imports_twice_without_duplicates_and_its_file_stays_as_it_was(client, tmp_path):
    source = tmp_path / "unknown-bank.csv"
    source.write_bytes(csv_bytes())
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    body = upload(source.read_bytes(), MAPPING)
    preview = client.post("/api/imports/preview", json=body)
    assert preview.status_code == 200, preview.text
    shown = preview.json()
    assert (shown["rows_total"], shown["rows_new"], shown["rows_duplicate"]) == (3, 3, 0)
    assert shown["format"] == "Bank CSV (assigned columns)"
    assert {(row["booking_date"], row["counterparty"], row["purpose"], row["amount_cents"], row["currency"])
            for row in shown["sample"]} == {
        ("2025-01-03", "Stadtwerke Musterstadt", "Abschlag Januar", -4990, "EUR"),
        ("2025-01-15", "Muster GmbH", "Gehalt Januar", 250000, "EUR"),
        ("2025-01-20", "Kiosk am Markt", "Zeitung", -1200, "EUR")}
    assert shown["mapping_notes"] == []
    first = client.post("/api/imports", json=body)
    assert (first.status_code, first.json()["rows_new"]) == (200, 3), first.text
    again = client.post("/api/imports/preview", json=body).json()
    assert (again["rows_new"], again["rows_duplicate"]) == (0, 3)
    second = client.post("/api/imports", json=body)
    assert (second.status_code, second.json()["rows_new"]) == (200, 0)
    assert len(client.get("/api/transactions").json()) == 3
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before


def test_the_preview_and_the_import_read_the_same_bookings(client):
    body = upload(csv_bytes(), MAPPING)
    previewed = set(client.post("/api/imports/preview", json=body).json()["new_fingerprints"])
    client.post("/api/imports", json=body)
    stored = {(row["booking_date"], row["amount_cents"]) for row in client.get("/api/transactions").json()}
    assert len(previewed) == 3
    assert stored == {("2025-01-03", -4990), ("2025-01-15", 250000), ("2025-01-20", -1200)}


def test_a_reordered_header_finds_the_saved_assignment_and_reads_the_intended_fields(client):
    assert client.post("/api/imports", json=upload(csv_bytes(), MAPPING)).status_code == 200
    reordered = reorder([4, 3, 2, 1, 0])
    layout = client.post("/api/imports/layout", json=upload(reordered)).json()
    assert layout["saved"]["columns"] == MAPPING["columns"]
    preview = client.post("/api/imports/preview", json=upload(reordered, layout["saved"])).json()
    # Read by name, so the same bookings come out: every one is already there.
    assert (preview["rows_total"], preview["rows_duplicate"]) == (3, 3)
    assert {(row["counterparty"], row["amount_cents"]) for row in preview["sample"]} == {
        ("Stadtwerke Musterstadt", -4990), ("Muster GmbH", 250000), ("Kiosk am Markt", -1200)}


def test_a_renamed_column_drops_the_saved_assignment_and_the_old_one_asks_to_assign_again(client):
    assert client.post("/api/imports", json=upload(csv_bytes(), MAPPING)).status_code == 200
    renamed = csv_bytes(HEADER.replace("Value", "Sum"))
    assert client.post("/api/imports/layout", json=upload(renamed)).json()["saved"] is None
    refused = client.post("/api/imports/preview", json=upload(renamed, MAPPING))
    assert (refused.status_code, refused.json()["code"], refused.json()["params"]) == \
        (422, "mapping_stale", {"column": "Value"})


def test_a_saved_assignment_belongs_to_its_own_database(client, tmp_path):
    assert client.post("/api/imports", json=upload(csv_bytes(), MAPPING)).status_code == 200
    assert client.post("/api/imports/layout", json=upload(csv_bytes())).json()["saved"] is not None
    other = TestClient(main.create_app(tmp_path / "other", allowed_hosts=("testserver",)))
    assert other.post("/api/imports/layout", json=upload(csv_bytes())).json()["saved"] is None


def test_a_preview_saves_nothing_and_a_reset_forgets_the_assignment(client):
    client.post("/api/imports/preview", json=upload(csv_bytes(), MAPPING))
    assert client.post("/api/imports/layout", json=upload(csv_bytes())).json()["saved"] is None
    client.post("/api/imports", json=upload(csv_bytes(), MAPPING))
    assert client.delete("/api/data").status_code == 204
    assert client.post("/api/imports/layout", json=upload(csv_bytes())).json()["saved"] is None


@pytest.mark.parametrize("stored", [
    {"columns": {"booking_date": "Posted", "amount": "Value"}, "currency": "euro"},  # no longer a valid value
    {"columns": {"booking_date": "Posted", "amount": "Sum"}},  # names a column these columns lack
], ids=["invalid", "unfit"])
def test_a_saved_assignment_is_checked_on_reuse(client, stored):
    client.post("/api/imports", json=upload(csv_bytes(), MAPPING))
    # A second connection to the same database, as an older version would have left it.
    opened = Store(Path(client.get("/api/info").json()["database_file"]))
    try:
        opened.save_column_mapping(layout_key(HEADER.split(";")), stored)
    finally:
        opened.close()
    assert client.post("/api/imports/layout", json=upload(csv_bytes())).json()["saved"] is None


def test_invalid_rows_are_skipped_with_their_reason_and_counted(client):
    rows = (*ROWS, "31.02.2025;-1,00;Shop;Bad date;EUR", "21.01.2025;1,2,3;Shop;Bad amount;EUR",
            "22.01.2025;-3,00;Shop;Bad currency;??")
    preview = client.post("/api/imports/preview", json=upload(csv_bytes(rows=rows), MAPPING)).json()
    assert preview["rows_total"] == 3
    assert preview["skipped_count"] == 3
    assert [(item["line"], item["code"]) for item in preview["skipped_details"]] == [
        (5, "date_unreadable"), (6, "amount_unreadable"), (7, "currency_unknown")]


def test_an_incomplete_assignment_is_refused_before_reading(client):
    refused = client.post("/api/imports/preview", json=upload(csv_bytes(), {"columns": {"amount": "Value"}}))
    assert (refused.status_code, refused.json()["code"]) == (422, "mapping_incomplete")


def test_a_debit_and_credit_pair_stands_in_for_the_amount():
    content = csv_bytes("Posted;Out;In;Paid to", ("03.01.2025;49,90;;Stadtwerke", "05.01.2025;;100,00;Muster GmbH"))
    result = parse_mapped(content, "x.csv", Assignment(
        {"booking_date": "Posted", "debit": "Out", "credit": "In", "counterparty": "Paid to"}))
    assert [row.amount_cents for row in result.rows] == [-4990, 10000]
    assert "signs_one_way" not in result.notes


# --- what the preview asks the owner to check ---------------------------------------------------------

def test_dates_that_read_both_ways_are_flagged_until_the_owner_picks_an_order():
    rows = ("03/04/2025;-1,00;A;x;EUR", "05/06/2025;2,00;B;y;EUR")
    content = csv_bytes(rows=rows)
    unclear = parse_mapped(content, "x.csv", Assignment(MAPPING["columns"]))
    assert "dates_ambiguous" in unclear.notes
    assert [row.booking_date for row in unclear.rows] == ["2025-04-03", "2025-06-05"]  # day first until told
    chosen = parse_mapped(content, "x.csv", Assignment(MAPPING["columns"], month_first=True))
    assert "dates_ambiguous" not in chosen.notes
    assert [row.booking_date for row in chosen.rows] == ["2025-03-04", "2025-05-06"]


def test_a_date_above_twelve_proves_the_order():
    assert date_order(["01/31/2025", "02/03/2025"]) == "month_first"
    assert date_order(["31/01/2025", "02/03/2025"]) == "day_first"
    assert date_order(["2025-01-03", "01.01.2025"]) == ""
    rows = ("01/31/2025;-1,00;A;x;EUR", "02/03/2025;2,00;B;y;EUR")
    result = parse_mapped(csv_bytes(rows=rows), "x.csv", Assignment(MAPPING["columns"]))
    assert [row.booking_date for row in result.rows] == ["2025-01-31", "2025-02-03"]
    assert result.notes == []


def test_amounts_of_one_sign_are_flagged_and_the_owner_can_flip_them():
    rows = ("03.01.2025;49,90;A;x;EUR", "04.01.2025;12,00;B;y;EUR")
    written = parse_mapped(csv_bytes(rows=rows), "x.csv", Assignment(MAPPING["columns"]))
    assert "signs_one_way" in written.notes
    assert [row.amount_cents for row in written.rows] == [4990, 1200]
    flipped = parse_mapped(csv_bytes(rows=rows), "x.csv", Assignment(MAPPING["columns"], invert=True))
    assert [row.amount_cents for row in flipped.rows] == [-4990, -1200]


def test_without_a_currency_column_the_owner_names_the_currency():
    columns = {key: value for key, value in MAPPING["columns"].items() if key != "currency"}
    euro = parse_mapped(csv_bytes(), "x.csv", Assignment(columns))
    assert "currency_assumed" in euro.notes
    assert {row.currency for row in euro.rows} == {"EUR"}
    dollars = parse_mapped(csv_bytes(), "x.csv", Assignment(columns, currency="USD"))
    assert {row.currency for row in dollars.rows} == {"USD"}
    # Another currency is another booking: the identity counts it (csv_import.fingerprint).
    assert {row.fingerprint for row in euro.rows}.isdisjoint(row.fingerprint for row in dollars.rows)


# --- the routes a file is recognised by stay as they were ----------------------------------------------

def test_a_recognised_export_keeps_its_own_route_and_shows_no_notes(client):
    sample = export(end=date(2024, 3, 31))
    preview = client.post("/api/imports/preview", json=upload(sample, name="Umsaetze.csv")).json()
    assert preview["format"] == parse_csv(sample).format != "Bank CSV (assigned columns)"
    assert preview["mapping_notes"] == []


def test_a_camt053_statement_ignores_an_assignment(client):
    statement = (FIXTURES / "camt053_single.xml").read_bytes()
    preview = client.post("/api/imports/preview", json=upload(statement, MAPPING, "statement.xml")).json()
    assert (preview["format"], preview["rows_total"]) == ("CAMT.053", 1)
    layout = client.post("/api/imports/layout", json=upload(statement, name="statement.xml"))
    assert (layout.status_code, layout.json()["columns"]) == (200, [])
