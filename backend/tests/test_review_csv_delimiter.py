"""A semicolon export keeps its header when commas outnumber the semicolons."""
import pytest

from backend.app.csv_import import CsvFormatError, parse_csv

# Few columns, so the commas in the decimals and the quoted payee outnumber the semicolons.
PAYEE = "Muster, Max, Inhaber, Berlin, Filiale 1"


def semicolon_file() -> bytes:
    lines = [
        "Buchungstag;Betrag;Name",
        f'01.02.2025;-12,34;"{PAYEE}"',
        '02.02.2025;-1.234,50;"Kiosk, Ecke, Nord, Sued"',
        '03.02.2025;5,00;"Erstattung, Haus, Garten"',
    ]
    return ("\r\n".join(lines) + "\r\n").encode()


def test_semicolon_header_survives_commas_in_values():
    result = parse_csv(semicolon_file(), "export.csv")
    assert [(row.booking_date, row.amount_cents) for row in result.rows] == [
        ("2025-02-01", -1234), ("2025-02-02", -123450), ("2025-02-03", 500)]
    assert result.rows[0].counterparty == PAYEE
    assert not result.skipped


def test_comma_and_tab_files_still_parse():
    comma = b"Buchungstag,Betrag,Name\n01.02.2025,\"-12,34\",Kiosk\n"
    tab = b"Buchungstag\tBetrag\tName\n01.02.2025\t-12,34\tKiosk\n"
    for content in (comma, tab):
        assert [row.amount_cents for row in parse_csv(content, "x.csv").rows] == [-1234]


def test_a_file_without_a_header_keeps_the_format_error():
    with pytest.raises(CsvFormatError, match="No transaction header"):
        parse_csv(b"a;b;c\n1,2,3\n", "x.csv")
