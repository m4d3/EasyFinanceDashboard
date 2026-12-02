import pytest

from backend.app.csv_import import CsvFormatError, parse_amount, parse_csv
from backend.tests.sample_export import HEADER, export

HEADER_ONLY = (";".join(HEADER) + "\r\n").encode()


@pytest.mark.parametrize(("text", "cents"), [
    ("-12,34", -1234), ("1.234,56", 123456), ("1234.56", 123456), ("1,234.56", 123456),
    ("1.234", 123400), ("+5,00 €", 500), ("0,01", 1), ("", None),
])
def test_amounts_in_german_and_english_notation(text, cents):
    assert parse_amount(text) == cents


def test_the_banks_header_without_rows_parses_to_nothing():
    result = parse_csv(HEADER_ONLY, "Umsaetze_DE02120300000000202051_2026.03.11.csv")
    assert result.format == "Atruvia (GLS Bank / Volksbank)"
    assert result.rows == []


def test_sample_export_maps_every_column():
    result = parse_csv(export(), "export.csv")
    rent = next(row for row in result.rows if row.purpose == "Miete Wohnung 3 OG")
    assert rent.account_iban == "DE02120300000000202051"
    assert rent.booking_date == "2024-01-01"
    assert rent.amount_cents == -95000
    assert rent.counterparty == "Hausverwaltung Sonnenhof"
    assert rent.booking_text == "Dauerauftrag"
    assert rent.balance_cents is not None
    netflix = next(row for row in result.rows if row.counterparty.startswith("Netflix"))
    assert (netflix.creditor_id, netflix.mandate_ref) == ("NL07ZZZ000000000000", "NFX-123")
    assert not result.skipped


def test_identical_bookings_stay_separate_but_reimports_match():
    row = "Giro;DE02120300000000202051;;;01.02.2025;01.02.2025;Kiosk;;;Kartenzahlung;Kaffee;-2,50;EUR;;;;;\r\n"
    content = HEADER_ONLY + (row * 2).encode()
    first = [item.fingerprint for item in parse_csv(content).rows]
    again = [item.fingerprint for item in parse_csv(content).rows]
    assert len(set(first)) == 2
    assert first == again


def test_windows_1252_with_preamble_and_debit_credit_columns():
    content = ("Kontoauszug;IBAN DE89 3704 0044 0532 0130 00\n\n"
               "Buchungsdatum;Wertstellung;Empfänger;Verwendungszweck;Soll;Haben\n"
               "02.01.2025;02.01.2025;Bäckerei Müller;Brötchen;3,20;\n"
               "03.01.2025;03.01.2025;Arbeitgeber;Gehalt;;2.500,00\n").encode("cp1252")
    result = parse_csv(content)
    assert [row.amount_cents for row in result.rows] == [-320, 250000]
    assert result.rows[0].counterparty == "Bäckerei Müller"
    assert result.rows[0].account_iban == "DE89370400440532013000"


def test_unrelated_csv_is_refused_with_a_next_step():
    with pytest.raises(CsvFormatError, match="Export the account statement"):
        parse_csv(b"name,score\nalice,3\n")
