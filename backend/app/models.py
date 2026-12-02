"""Pydantic contracts of the HTTP API; the TypeScript SDK is generated from these."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from .rules import Direction, Field as RuleField, MatchType

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
AccountKind = Literal["checking", "savings", "credit_card", "wallet"]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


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


class TransactionUpdate(BaseModel):
    ids: Annotated[list[int], Field(min_length=1, max_length=100_000)]
    set_category: bool = False
    category_id: int | None = None
    add_tags: list[Tag] = []
    remove_tags: list[Tag] = []
    note: Annotated[str, StringConstraints(max_length=500)] | None = None


class UpdateResult(BaseModel):
    updated: int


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


class ImportPreview(BaseModel):
    file_name: str
    format: str
    rows_total: int
    rows_new: int
    rows_duplicate: int
    pending: int
    first_date: str | None
    last_date: str | None
    accounts: list[PreviewAccount]
    invertible: bool
    inverted: bool
    skipped: list[str]
    sample: list[PreviewRow]


class Account(BaseModel):
    key: str
    name: str
    kind: AccountKind
    bank: str
    transactions: int
    first_date: str | None
    last_date: str | None
    has_balance: bool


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


class CategoryInput(BaseModel):
    name: Name
    group: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = "Other"
    color: Color = "#8a8f98"
    excluded: bool = False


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


class AppInfo(BaseModel):
    version: str
    data_folder: str
    database_file: str
    # Set when FINANCE_DASHBOARD_DATA names the folder: Settings cannot change it then.
    data_folder_fixed: bool = False
    # Why the app did not open the saved data folder at start, and what to do; None when it did.
    data_folder_problem: str | None = None
    transactions: int
    first_date: str | None
    last_date: str | None


class DataFolderChange(BaseModel):
    folder: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    # "move" copies the database into the folder; "use" opens the database already there.
    mode: Literal["move", "use"] = "move"
