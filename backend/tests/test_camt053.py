"""CAMT.053 statements import like a CSV export: the same rows, preview, duplicate check and refusals.

The fixtures are synthetic, written by hand from the published camt.053.001.02 and .08 schemas."""
import base64
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.app import main
from backend.app.camt import CamtFormatError, is_xml, parse_camt
from backend.app.messages import MessageCode

FIXTURES = Path(__file__).parent / "fixtures"
OWN_IBAN = "DE89370400440532013000"


def fixture(name: str) -> bytes:
    return (FIXTURES / f"camt053_{name}.xml").read_bytes()


def upload(content: bytes, name: str) -> dict:
    return {"file_name": name, "content_base64": base64.b64encode(content).decode()}


@pytest.fixture
def client(tmp_path):
    return TestClient(main.create_app(tmp_path, allowed_hosts=("testserver",)))


def test_a_single_entry_maps_dates_amount_parties_and_references():
    result = parse_camt(fixture("single"))
    assert result.format == "CAMT.053"
    (row,) = result.rows
    assert (row.account_iban, row.booking_date, row.value_date) == (OWN_IBAN, "2025-01-03", "2025-01-02")
    assert (row.amount_cents, row.currency) == (-4990, "EUR")
    assert (row.counterparty, row.counterparty_iban, row.counterparty_bic) == \
        ("Stadtwerke Musterstadt", "DE75512108001245126199", "SOLADEST600")
    assert row.purpose == "Abschlag Strom Januar 2025 Vertragskonto 123456"
    assert (row.creditor_id, row.mandate_ref, row.booking_text) == ("DE98ZZZ09999999999", "STW-4711", "Lastschrift")
    (account,) = result.accounts
    assert (account.key, account.name, account.kind, account.bank) == \
        (OWN_IBAN, "Musterbank Girokonto ••3000", "checking", "Musterbank")
    assert not result.skipped


def test_a_batch_entry_becomes_one_row_per_transaction():
    rows = [row for row in parse_camt(fixture("batch")).rows if row.booking_date == "2025-02-03"]
    assert [(row.counterparty, row.counterparty_iban, row.amount_cents, row.purpose) for row in rows] == [
        ("Hausverwaltung Sonnenhof", "DE02100100100006820101", -95000, "Miete Februar 2025 Wohnung 3 OG"),
        ("Musikschule Klangfarbe", "DE12500105170648489890", -8456, "Unterricht Februar"),
        ("Sportverein Blau-Weiss", "DE27100777770209299700", -20000, "Jahresbeitrag 2025"),
    ]
    assert sum(row.amount_cents for row in rows) == -123456  # the entry's own total
    assert rows[0].counterparty_bic == "PBNKDEFFXXX"
    assert {row.booking_text for row in rows} == {"Sammelüberweisung"}
    assert len({row.fingerprint for row in rows}) == 3


def test_a_credit_names_the_payer_and_reads_a_booking_date_with_time():
    salary = next(row for row in parse_camt(fixture("batch")).rows if row.amount_cents > 100000)
    assert (salary.amount_cents, salary.booking_date, salary.value_date) == (320000, "2025-02-27", "2025-02-28")
    assert (salary.counterparty, salary.counterparty_iban, salary.counterparty_bic) == \
        ("Beispiel GmbH", "DE44500105175407324931", "INGDDEFFXXX")
    assert (salary.purpose, salary.creditor_id) == ("Gehalt Februar 2025", "")


def test_a_returned_direct_debit_is_money_in_from_the_original_creditor():
    returned = next(row for row in parse_camt(fixture("batch")).rows if row.booking_date == "2025-02-05")
    assert returned.amount_cents == 4990
    assert (returned.counterparty, returned.counterparty_iban) == ("Stadtwerke Musterstadt", "DE75512108001245126199")
    assert (returned.creditor_id, returned.mandate_ref, returned.booking_text) == \
        ("DE98ZZZ09999999999", "STW-4711", "Rücklastschrift")


def test_a_file_with_a_doctype_is_refused_before_it_is_read(client):
    with pytest.raises(CamtFormatError) as raised:
        parse_camt(fixture("doctype"))
    assert raised.value.code == MessageCode.XML_DOCTYPE_REFUSED
    response = client.post("/api/imports/preview", json=upload(fixture("doctype"), "statement.xml"))
    assert (response.status_code, response.json()["code"]) == (422, "xml_doctype_refused")


def test_xml_that_is_not_a_statement_is_refused(client):
    response = client.post("/api/imports/preview", json=upload(fixture("not_statement"), "order.xml"))
    assert (response.status_code, response.json()["code"]) == (422, "xml_not_camt053")
    intraday = fixture("single").replace(b"camt.053.001.02", b"camt.052.001.02")
    with pytest.raises(CamtFormatError) as raised:
        parse_camt(intraday)
    assert raised.value.code == MessageCode.XML_NOT_CAMT053


def test_a_cut_off_file_names_the_line_it_breaks_at(client):
    content = fixture("batch")
    cut = content[:content.index(b"<Ntry>") + 200]
    response = client.post("/api/imports/preview", json=upload(cut, "statement.xml"))
    body = response.json()
    assert (response.status_code, body["code"]) == (422, "xml_damaged")
    assert body["params"]["line"] == cut.count(b"\n") + 1


def test_the_format_is_read_from_the_content_not_the_name(client):
    renamed = client.post("/api/imports/preview", json=upload(fixture("single"), "Umsaetze.csv"))
    assert (renamed.status_code, renamed.json()["format"]) == (200, "CAMT.053")
    csv_named_xml = "Buchungstag;Empfänger;Verwendungszweck;Betrag\r\n03.01.2025;Kiosk;Kaffee;-2,50\r\n".encode()
    assert not is_xml(csv_named_xml)
    assert client.post("/api/imports/preview", json=upload(csv_named_xml, "export.xml")).json()["rows_total"] == 1
    assert is_xml(b"\xef\xbb\xbf\r\n  " + fixture("single"))


def test_preview_and_import_share_the_duplicate_check_so_a_reimport_adds_nothing(client):
    statement = upload(fixture("batch"), "camt053_2025-02.xml")
    preview = client.post("/api/imports/preview", json=statement).json()
    assert (preview["rows_total"], preview["rows_new"], preview["first_date"], preview["last_date"]) == \
        (5, 5, "2025-02-03", "2025-02-27")
    assert [account["key"] for account in preview["accounts"]] == [OWN_IBAN]
    first = client.post("/api/imports", json=statement).json()
    assert (first["format"], first["rows_new"]) == ("CAMT.053", 5)
    assert client.post("/api/imports/preview", json=statement).json()["rows_new"] == 0
    assert client.post("/api/imports", json=statement).json()["rows_new"] == 0
    stored = client.get("/api/transactions").json()
    assert sorted(item["amount_cents"] for item in stored) == [-95000, -20000, -8456, 4990, 320000]
