"""Currency symbols are normalised and unknown currency cells are skipped with a diagnostic."""
from backend.app.csv_import import parse_csv


def file_with(*currencies: str) -> bytes:
    lines = ["Buchungstag;Betrag;Waehrung;Name"]
    lines += [f"0{day}.02.2025;-10,00;{currency};Shop {day}" for day, currency in enumerate(currencies, 1)]
    return ("\r\n".join(lines) + "\r\n").encode()


def test_euro_symbol_imports_as_eur_at_the_original_amount():
    result = parse_csv(file_with("EUR", "€", "eur"), "x.csv")
    assert [(row.currency, row.amount_cents) for row in result.rows] == [("EUR", -1000)] * 3
    assert not result.skipped


def test_unrecognised_currency_is_skipped_with_a_line_diagnostic():
    result = parse_csv(file_with("EUR", "??", "USD"), "x.csv")
    assert [row.currency for row in result.rows] == ["EUR", "USD"]
    assert len(result.skipped) == 1
    assert "Line 3" in result.skipped[0] and "'??'" in result.skipped[0] and "EUR" in result.skipped[0]
