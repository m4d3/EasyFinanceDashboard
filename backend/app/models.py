"""Pydantic contracts of the HTTP API; the TypeScript SDK is generated from these."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from .messages import MessageCode
from .rules import Direction, Field as RuleField, MatchType

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
AccountKind = Literal["checking", "savings", "credit_card", "wallet"]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Month = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]  # a calendar month, "2026-05"


class ApiError(BaseModel):
    """The body of every error response. `detail` is the English text (a list of problems for
    code request_invalid) and stays for one release; the UI translates by `code` and `params`."""
    detail: str | list[Any]
    code: MessageCode
    params: dict[str, str | int | float]


class SplitPart(BaseModel):
    """One category's share of a split booking, in signed cents of the booking's own currency."""
    # None once the part's category was deleted: the money stays allocated, uncategorised.
    category_id: int | None
    amount_cents: int


class Transaction(BaseModel):
    id: int
    import_id: int
    account_iban: str
    account_name: str
    booking_date: str
    value_date: str
    counterparty: str
    counterparty_iban: str
    counterparty_bic: str
    booking_text: str
    purpose: str
    amount_cents: int
    currency: str
    balance_cents: int | None
    bank_note: str
    creditor_id: str
    mandate_ref: str
    category_id: int | None
    category_manual: bool
    note: str
    tags: list[str]
    # The parts a booking is split into, in the order the owner listed them; empty for a booking counted
    # under its own category. While split, reports count the parts and no report reads `category_id`.
    # The default keeps the field optional in the generated client, like Category.seed_key.
    splits: list[SplitPart] = []


def nonzero(cents: int) -> int:
    if cents == 0:
        raise ValueError("a part needs an amount other than zero")
    return cents


class SplitPartInput(BaseModel):
    category_id: int
    # The bound only keeps a typo from becoming a number no total can show (as SpendingTarget's).
    amount_cents: Annotated[int, Field(ge=-10_000_000_000, le=10_000_000_000), AfterValidator(nonzero)]


class SplitInput(BaseModel):
    """The parts that replace a booking's split; they must add up exactly to its amount. One part is no
    split: DELETE the split to count the booking under one category again."""
    parts: Annotated[list[SplitPartInput], Field(min_length=2, max_length=20)]


class ExportSelection(BaseModel):
    """The bookings to export, in the order the file lists them. The two category fields repeat the page's
    category filter: a split booking then writes only the parts that filter selects (Uncategorised is -1 in
    `categories`, as on the page), so the file sums to the page total. Without them every part is written."""
    ids: Annotated[list[int], Field(min_length=1, max_length=100_000)]
    categories: Annotated[list[int], Field(max_length=1_000)] | None = None
    uncategorised: bool = False


class TransactionUpdate(BaseModel):
    ids: Annotated[list[int], Field(min_length=1, max_length=100_000)]
    set_category: bool = False
    category_id: int | None = None
    add_tags: list[Tag] = []
    remove_tags: list[Tag] = []
    note: Annotated[str, StringConstraints(max_length=500)] | None = None


class UpdateResult(BaseModel):
    # The distinct selected bookings that still exist.
    updated: int
    # Split bookings among them whose parts a category change left alone; left out of the answer when none.
    skipped: int = 0


# The fields of a column assignment (csv_mapping.FIELDS); debit and credit stand in for the amount together.
MappedField = Literal["booking_date", "amount", "debit", "credit", "counterparty", "purpose", "currency"]
# What a preview read through a column assignment asks the owner to check (csv_mapping).
MappingNote = Literal["dates_ambiguous", "signs_one_way", "currency_assumed"]
ColumnName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ColumnMapping(BaseModel):
    """The owner's assignment of an unrecognised CSV layout's columns, each named by its header text."""
    columns: dict[MappedField, ColumnName]
    # None reads the dates the way they prove (a part above 12), else day first.
    month_first: bool | None = None
    # True when the file writes money out as positive amounts.
    invert: bool = False
    # The currency of a booking that has no currency column or an empty cell there.
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] = "EUR"


class CsvUpload(BaseModel):
    file_name: Annotated[str, StringConstraints(max_length=260)]
    # Base64 keeps the bytes intact so the server can detect the file's encoding itself.
    # 40 MB of base64 is ~30 MB of CSV, several decades of bookings.
    content_base64: Annotated[str, StringConstraints(max_length=40_000_000)]
    # None keeps the detected sign convention; True/False forces "charges are positive" on or off.
    invert: bool | None = None
    # Applied when the file holds exactly one account.
    account_name: Name | None = None
    account_kind: AccountKind | None = None
    # Reads a CSV layout no bank profile recognises; a CAMT.053 file ignores it.
    mapping: ColumnMapping | None = None


class LayoutColumn(BaseModel):
    name: str
    examples: list[str]


class ImportLayout(BaseModel):
    """The columns of a CSV file the importer did not recognise, for the owner to assign."""
    columns: list[LayoutColumn]
    # The assignment saved for this header (the same column names, in any order) by an earlier import.
    saved: ColumnMapping | None
    # The fields whose column a common name already gives away.
    suggested: dict[MappedField, str]


class PreviewRow(BaseModel):
    booking_date: str
    counterparty: str
    purpose: str
    amount_cents: int
    currency: str
    duplicate: bool


class PreviewAccount(BaseModel):
    key: str
    name: str
    kind: AccountKind
    bank: str
    known: bool


class SkippedLine(BaseModel):
    line: int
    code: MessageCode
    params: dict[str, str | int | float]


class ImportPreview(BaseModel):
    file_name: str
    format: str
    rows_total: int
    rows_new: int
    rows_duplicate: int
    # The identities of the rows_new bookings. Two files may hold the same new booking, so a batch
    # counts what it adds as the union of these sets, never the sum of rows_new.
    new_fingerprints: list[str]
    pending: int
    first_date: str | None
    last_date: str | None
    accounts: list[PreviewAccount]
    invertible: bool
    inverted: bool
    skipped: list[str]  # the first rejected lines, as examples
    skipped_details: list[SkippedLine]  # the same examples, one each in the same order, as code + params
    skipped_count: int  # every rejected line; pending bookings and balance lines are not among them
    sample: list[PreviewRow]
    mapping_notes: list[MappingNote] = []


class Account(BaseModel):
    key: str
    name: str
    kind: AccountKind
    bank: str
    transactions: int
    first_date: str | None
    last_date: str | None
    has_balance: bool
    # The keys a reimport moved this account's bookings away from, so what was saved for one of them (a
    # view of the Transactions page) finds this account.
    moved_from: list[str] = []


class AccountUpdate(BaseModel):
    key: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    name: Name
    kind: AccountKind


class ImportRecord(BaseModel):
    id: int
    file_name: str
    imported_at: str
    format: str
    rows_total: int
    rows_new: int
    first_date: str | None
    last_date: str | None


class Category(BaseModel):
    id: int
    name: str
    group: str
    color: str
    excluded: bool
    transaction_count: int
    # Set while `name` / `group` still read as the starter text the UI translates by this key; an edit of
    # that text clears it, and a category the owner creates never has one. The default keeps the field
    # optional in the generated client, so a caller that builds a Category by hand still type-checks.
    seed_key: str | None = None
    group_key: str | None = None


class CategoryInput(BaseModel):
    name: Name
    group: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = "Other"
    color: Color = "#8a8f98"
    excluded: bool = False


class SpendingTarget(BaseModel):
    """The owner's spending target for one category in one calendar month, for all accounts together.
    Keyed by the category's id, so a rename keeps it. No row is no target; 0 is a target of nothing."""
    category_id: int
    month: Month
    # Euro cents. The upper bound only keeps a typo from becoming a number no total can show.
    amount_cents: Annotated[int, Field(ge=0, le=10_000_000_000)]


class RuleInput(BaseModel):
    pattern: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    field: RuleField = "any"
    match_type: MatchType = "contains"
    direction: Direction = "any"
    category_id: int | None = None
    tags: list[Tag] = []
    enabled: bool = True


class Rule(RuleInput):
    id: int
    position: int


class RuleTestResult(BaseModel):
    matches: int
    sample: list[str]


class TagSummary(BaseModel):
    name: str
    count: int


class TagRename(BaseModel):
    old: Tag
    new: Tag


class RecurringSeries(BaseModel):
    key: str
    name: str
    purpose: str
    cadence: str
    interval_days: float
    direction: Literal["in", "out"]
    currency: str
    count: int
    first_date: str
    last_date: str
    next_date: str
    typical_amount_cents: int
    last_amount_cents: int
    yearly_amount_cents: int
    amount_varies: bool
    price_change_pct: float | None
    active: bool
    category_id: int | None
    status: Literal["auto", "confirmed", "ignored"]
    transaction_ids: list[int]


class RecurringStatusInput(BaseModel):
    key: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    status: Literal["auto", "confirmed", "ignored"]
    # The account the key was listed for; empty for the series of all accounts.
    account: Annotated[str, StringConstraints(max_length=300)] = ""


class AppInfo(BaseModel):
    version: str
    data_folder: str
    database_file: str
    # Created once with the database and kept when its file moves; the UI keys what it remembers by it.
    database_id: str
    # Set when FINANCE_DASHBOARD_DATA names the folder: Settings cannot change it then.
    data_folder_fixed: bool = False
    # Why the app did not open the saved data folder at start, and what to do; None when it did.
    data_folder_problem: str | None = None
    # The same notice as a message code and its params, for the UI to translate; None with no problem.
    data_folder_problem_code: MessageCode | None = None
    data_folder_problem_params: dict[str, str | int | float] = {}
    transactions: int
    first_date: str | None
    last_date: str | None


class DataFolderChange(BaseModel):
    folder: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    # "move" copies the database into the folder; "use" opens the database already there.
    mode: Literal["move", "use"] = "move"
