"""Read a CSV export that no bank profile recognises, through the owner's column assignment.

csv_import refuses such a file (HEADER_MISSING). The Import page then shows the file's columns
(layout_of), and the owner assigns them to booking date, amount (or debit and credit), payee,
purpose and currency. An assignment names columns by their header text, never by position, so an
export whose bank reorders its columns still reads; a header that lost an assigned column is refused
(MAPPING_STALE) and the owner assigns again. The rows go through csv_import.parse_section, so the
conversion, the skipped lines and the duplicate identity are those of every other CSV import.
Pure functions only, like csv_import: the caller hands in the bytes.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
import csv
from dataclasses import dataclass, replace
import hashlib
import io
import re

from .bank_profiles import GENERIC
from .csv_import import (DATE_CELL, CsvFormatError, Layout, ParseResult, column, decode, delimiters, map_columns,
                         normalise_header, parse_section)
from .messages import MessageCode

FORMAT = "Bank CSV (assigned columns)"
# The fields an owner can assign, as models.MappedField lists them.
FIELDS = ("booking_date", "amount", "debit", "credit", "counterparty", "purpose", "currency")
# What the preview asks the owner to check, as models.MappingNote lists them.
DATES_AMBIGUOUS, SIGNS_ONE_WAY, CURRENCY_ASSUMED = "dates_ambiguous", "signs_one_way", "currency_assumed"
EXAMPLES = 3  # values shown under each column name, enough to tell a date from an amount
NUMBER_CELL = re.compile(r"^\s*[-+]?[\d.,' ]+[-+]?\s*$")
DAY_MONTH = re.compile(r"^\s*(\d{1,2})[./-](\d{1,2})[./-]\d{2,4}")


@dataclass(frozen=True)
class Assignment:
    columns: dict[str, str]  # field -> the header text of its column
    month_first: bool | None = None  # None: as the dates themselves prove, else day first
    invert: bool = False  # the file writes money out as positive amounts
    currency: str = "EUR"  # the currency of every booking without a currency cell


@dataclass(frozen=True)
class Column:
    name: str
    examples: list[str]


@dataclass(frozen=True)
class FileLayout:
    columns: list[Column]
    key: str  # what a saved assignment for this header is found by
    suggested: dict[str, str]  # field -> column, for the columns the generic aliases already name


def complete(columns: dict[str, str]) -> bool:
    return "booking_date" in columns and ("amount" in columns or {"debit", "credit"} <= columns.keys())


def layout_key(header: list[str]) -> str:
    """The column names of a header, normalised and sorted: the same columns in another order give the
    same key, so a saved assignment still applies; a renamed, added or removed column gives another."""
    return "|".join(sorted({name for name in map(normalise_header, header) if name}))


def account_key(layout: str) -> str:
    """The account of a file that names no IBAN: one per layout, so two banks' exports are two accounts
    and the same layout reimports into its own. A card or wallet file's account is "card:<this key>"
    or "wallet:<this key>" (csv_import.account_for)."""
    return f"csv-{hashlib.sha256(layout.encode()).hexdigest()[:8]}"


def fits(layout: FileLayout, columns: dict[str, str]) -> bool:
    """Whether every column an assignment names is in the layout, so it reads what it was made for."""
    names = set(layout.key.split("|"))
    return complete(columns) and all(normalise_header(name) in names for name in columns.values())


def tables(text: str) -> Iterator[list[list[str]]]:
    """The file's rows split at each delimiter it may use, the most frequent first."""
    for delimiter in delimiters(text):
        yield list(csv.reader(io.StringIO(text), delimiter=delimiter))


def wide_rows(rows: list[list[str]]) -> list[int]:
    """The indexes of the rows as wide as most of the file's rows (a preamble line is narrower)."""
    widths = Counter(len(row) for row in rows if len(row) > 1)
    if not widths:
        return []
    width = widths.most_common(1)[0][0]
    return [index for index, row in enumerate(rows) if len(row) == width]


def named_header(rows: list[list[str]]) -> int | None:
    """The first of the wide rows whose every cell is a name rather than a date or a number."""
    return next((index for index in wide_rows(rows) if all(
        value.strip() and not DATE_CELL.match(value) and not NUMBER_CELL.match(value) for value in rows[index])),
        None)


def header_index(rows: list[list[str]]) -> int | None:
    """The row that names the columns of a file no profile recognises: the named header, failing that
    the first wide row. None when no row has two cells."""
    wide = wide_rows(rows)
    named = named_header(rows)
    return named if named is not None else (wide[0] if wide else None)


def dated_below(rows: list[list[str]], index: int) -> bool:
    """Whether a row below `index`, as wide as it, holds a date: a header names columns of bookings."""
    return any(len(row) == len(rows[index]) and any(DATE_CELL.match(value) for value in row)
               for row in rows[index + 1:])


def header_rank(rows: list[list[str]]) -> int:
    """2 for a table whose named header stands over dated rows, 1 for a named header alone, else 0.
    A semicolon file whose comma-rich purpose comes first splits at the comma into a row of names
    ("REWE", " Berlin", ..., "Kasse 2;03.01.2025;-12", "34;EUR"), and no date stands below it."""
    index = named_header(rows)
    if index is None:
        return 0
    return 2 if dated_below(rows, index) else 1


def ranked_tables(text: str) -> list[list[list[str]]]:
    """The file's tables, the one with the best header first and ties in delimiter order (tables):
    layout_of and parse_mapped read them in this order, so both key the file by the same header."""
    return sorted(tables(text), key=header_rank, reverse=True)


def best_table(text: str) -> list[list[str]]:
    """The file's rows at the delimiter that yields a header, tried most frequent first like
    csv_import.split_rows: a semicolon file whose decimal commas outnumber its semicolons splits into
    cells like "03.01.2025;REWE" at the comma, and no row of that table is a header. With no header at
    any delimiter, the most frequent one's rows."""
    return next(iter(ranked_tables(text)), [])


def text_of(content: bytes) -> str:
    text = decode(content)
    if not text.strip():
        raise CsvFormatError(MessageCode.FILE_EMPTY)
    return text


def layout_of(content: bytes) -> FileLayout:
    """The columns the owner can assign, each with its first values. A name met twice is listed once:
    an assignment finds its column by name, and the first such column is the one it reads."""
    rows = best_table(text_of(content))
    index = header_index(rows)
    if index is None:
        raise CsvFormatError(MessageCode.HEADER_MISSING)
    header = rows[index]
    data = [row for row in rows[index + 1:] if any(value.strip() for value in row)][:EXAMPLES]
    columns: dict[str, Column] = {}
    for position, name in enumerate(header):
        key = normalise_header(name)
        if key and key not in columns:
            columns[key] = Column(name.strip(), [column(row, position) for row in data])
    suggested = {field: header[position].strip() for field, position in map_columns(header).items()
                 if field in FIELDS and normalise_header(header[position])}
    return FileLayout(list(columns.values()), layout_key(header), suggested)


def date_order(cells: list[str]) -> str:
    """"day_first" or "month_first" when a date proves it (a part above 12), "unclear" when some date
    reads both ways (03/04/2025), "" when none does (ISO dates, or every day equals its month)."""
    pairs = [(int(found[1]), int(found[2])) for found in map(DAY_MONTH.match, cells) if found]
    if any(first > 12 for first, _ in pairs):
        return "day_first"
    if any(second > 12 for _, second in pairs):
        return "month_first"
    return "unclear" if any(first != second for first, second in pairs) else ""


def parse_mapped(content: bytes, file_name: str, assignment: Assignment) -> ParseResult:
    """The file's bookings, read through `assignment`. The header is the first row that names every
    assigned column, in the first table that has one (ranked_tables)."""
    if not complete(assignment.columns):
        raise CsvFormatError(MessageCode.MAPPING_INCOMPLETE)
    text = text_of(content)
    wanted = {field: normalise_header(name) for field, name in assignment.columns.items()}
    for rows in ranked_tables(text):
        for index, row in enumerate(rows):
            names = [normalise_header(value) for value in row]
            if all(name and name in names for name in wanted.values()):
                return read(rows, index, {field: names.index(name) for field, name in wanted.items()},
                            file_name, assignment)
    rows = best_table(text)
    guess = header_index(rows)
    present = {normalise_header(value) for value in rows[guess]} if guess is not None else set()
    missing = next((name for field, name in assignment.columns.items()
                    if not wanted[field] or wanted[field] not in present), next(iter(assignment.columns.values())))
    raise CsvFormatError(MessageCode.MAPPING_STALE, column=missing)


def read(rows: list[list[str]], index: int, columns: dict[str, int], file_name: str,
         assignment: Assignment) -> ParseResult:
    order = date_order([column(row, columns["booking_date"]) for row in rows[index + 1:]])
    month_first = order == "month_first" if assignment.month_first is None else assignment.month_first
    # GENERIC is a checking account; its own sign switch is the owner's, since a card-only switch
    # (parse_section.flips) would leave a checking account's signs as written.
    key = layout_key(rows[index])
    profile = replace(GENERIC, invert=assignment.invert, account_key=account_key(key))
    layout = Layout(profile, columns, month_first, assignment.currency)
    result = ParseResult(format=FORMAT, rows=[], layout=key)
    parse_section(rows, index, len(rows), rows[:index], file_name, None, result, {}, layout)
    if assignment.month_first is None and order == "unclear":
        result.notes.append(DATES_AMBIGUOUS)
    if "amount" in columns and len(result.rows) > 1 and len({row.amount_cents > 0 for row in result.rows}) == 1:
        result.notes.append(SIGNS_ONE_WAY)
    if "currency" not in columns:
        result.notes.append(CURRENCY_ASSUMED)
    return result
