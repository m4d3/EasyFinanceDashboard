"""Every message the API shows a person, as a stable machine code plus parameters.

The UI translates by `code` and fills the `{name}` slots from `params`; the English `detail` text that
travels beside them stays for one release so an older UI keeps working. The English text is always
rendered FROM the template here, so the code and the sentence cannot drift. To add a message, see
"Message codes" in docs/development.md. A code never changes meaning once released: add a new one.
"""
from __future__ import annotations

from enum import StrEnum

Params = dict[str, str | int | float]


class MessageCode(StrEnum):
    # request and session guards
    SESSION_MISSING = "session_missing"
    HOST_REFUSED = "host_refused"
    ORIGIN_REFUSED = "origin_refused"
    REQUEST_INVALID = "request_invalid"
    REQUEST_FAILED = "request_failed"
    # the file and the import
    UPLOAD_UNREADABLE = "upload_unreadable"
    FILE_EMPTY = "file_empty"
    HEADER_MISSING = "header_missing"
    NO_BOOKED_TRANSACTIONS = "no_booked_transactions"
    ONLY_PENDING_TRANSACTIONS = "only_pending_transactions"
    AMOUNT_UNREADABLE = "amount_unreadable"
    DATE_UNREADABLE = "date_unreadable"
    CURRENCY_UNKNOWN = "currency_unknown"
    MAPPING_INCOMPLETE = "mapping_incomplete"
    MAPPING_STALE = "mapping_stale"
    XML_DOCTYPE_REFUSED = "xml_doctype_refused"
    XML_NOT_CAMT053 = "xml_not_camt053"
    XML_DAMAGED = "xml_damaged"
    # records that do not exist (any more)
    IMPORT_NOT_FOUND = "import_not_found"
    ACCOUNT_NOT_FOUND = "account_not_found"
    BOOKINGS_NOT_FOUND = "bookings_not_found"
    BOOKINGS_PARTLY_MISSING = "bookings_partly_missing"
    CATEGORY_NOT_FOUND = "category_not_found"
    RULE_NOT_FOUND = "rule_not_found"
    RECURRING_NOT_FOUND = "recurring_not_found"
    # input the owner can correct
    CATEGORY_NAME_TAKEN = "category_name_taken"
    TAG_EMPTY = "tag_empty"
    REGEX_INVALID = "regex_invalid"
    REGEX_TOO_SLOW = "regex_too_slow"
    SPLIT_SUM_MISMATCH = "split_sum_mismatch"
    # the data folder
    FOLDER_FIXED_BY_ENVIRONMENT = "folder_fixed_by_environment"
    DATA_FOLDER_UNAVAILABLE = "data_folder_unavailable"
    FOLDER_NOT_ABSOLUTE = "folder_not_absolute"
    FOLDER_IN_PROGRAM = "folder_in_program"
    FOLDER_UNCHANGED = "folder_unchanged"
    FOLDER_NOT_WRITABLE = "folder_not_writable"
    FOLDER_HAS_DATABASE = "folder_has_database"
    FOLDER_HAS_NO_DATABASE = "folder_has_no_database"
    DATABASE_NOT_DASHBOARD = "database_not_dashboard"
    DATABASE_MOVE_FAILED = "database_move_failed"
    DATABASE_OPEN_FAILED = "database_open_failed"


# One English template per code, `str.format` slots named like the params. Written out, not built
# from pieces, so a translator reads the whole sentence.
TEMPLATES: dict[MessageCode, str] = {
    MessageCode.SESSION_MISSING: "Open the app from its own window, or use the link printed in the terminal.",
    MessageCode.HOST_REFUSED: "This app only answers on its own loopback address.",
    MessageCode.ORIGIN_REFUSED: "Requests from other web pages are refused.",
    # The `detail` of this one stays the validation library's own list of problems; `fields` names them.
    MessageCode.REQUEST_INVALID: "The request was not valid ({fields}). Check the values and try again.",
    MessageCode.REQUEST_FAILED: "The request failed ({status}). Reload the page and try again.",
    MessageCode.UPLOAD_UNREADABLE: "The file could not be transferred. Choose it again.",
    MessageCode.FILE_EMPTY: "The file is empty. Choose a CSV export that contains transactions.",
    MessageCode.HEADER_MISSING: "No transaction header found. Export the account statement as CSV from online "
                                "banking; the file needs at least a booking date and an amount column.",
    MessageCode.NO_BOOKED_TRANSACTIONS: "The file contains no booked transactions. Export a time range that has "
                                        "transactions.",
    MessageCode.ONLY_PENDING_TRANSACTIONS: "The file contains no booked transactions. It holds {pending} pending "
                                           "bookings; import it again once the bank has booked them.",
    MessageCode.AMOUNT_UNREADABLE: "Cannot read the amount '{text}'. Expected a number such as -12,34.",
    MessageCode.DATE_UNREADABLE: "Cannot read the date '{text}'. Expected a date such as 31.12.2025.",
    MessageCode.CURRENCY_UNKNOWN: "Unknown currency '{currency}'. Use a three-letter code such as EUR.",
    MessageCode.MAPPING_INCOMPLETE: "Assign a column to the booking date and to the amount, or to both debit and "
                                    "credit.",
    MessageCode.MAPPING_STALE: "The file has no column '{column}', which the column assignment uses. Assign the "
                               "columns again.",
    MessageCode.XML_DOCTYPE_REFUSED: "The file declares a document type (DOCTYPE), which a CAMT.053 statement never "
                                     "does, so it was not read. Export the statement again as CAMT.053 or CSV from "
                                     "online banking.",
    MessageCode.XML_NOT_CAMT053: "This XML file is not a CAMT.053 bank statement. Export the account statement as "
                                 "CAMT.053 or CSV from online banking.",
    MessageCode.XML_DAMAGED: "The XML file is damaged or cut off at line {line}. Export the statement again from "
                             "online banking.",
    MessageCode.IMPORT_NOT_FOUND: "Import {import_id} does not exist.",
    MessageCode.ACCOUNT_NOT_FOUND: "This account does not exist any more. Reload the page.",
    MessageCode.BOOKINGS_NOT_FOUND: "None of the selected bookings exist any more. Reload the page and select again.",
    MessageCode.BOOKINGS_PARTLY_MISSING: "{missing} of the selected bookings do not exist any more, so nothing was "
                                         "exported. Reload the page and select again.",
    MessageCode.CATEGORY_NOT_FOUND: "Category {category_id} does not exist. Reload the page to see current "
                                    "categories.",
    MessageCode.RULE_NOT_FOUND: "Rule {rule_id} does not exist. Reload the page to see current rules.",
    MessageCode.RECURRING_NOT_FOUND: "This recurring payment is no longer detected. Reload the page.",
    MessageCode.CATEGORY_NAME_TAKEN: "A category named '{name}' already exists. Choose another name.",
    MessageCode.TAG_EMPTY: "A tag needs at least one visible character.",
    MessageCode.REGEX_INVALID: "The pattern is not a valid regular expression: {reason}.",
    MessageCode.REGEX_TOO_SLOW: "This regular expression needs more than {seconds:g} s to check your bookings, so it "
                                "would hold up the app. Simplify it: avoid a repeat inside a repeat such as (a+)+ or "
                                "(a|aa)+, or use 'contains' or 'starts with' instead.",
    MessageCode.SPLIT_SUM_MISMATCH: "The parts add up to {parts} {currency}, but the booking is {amount} {currency}. "
                                    "Change the parts so they add up to the booking exactly; the split was not "
                                    "changed.",
    MessageCode.FOLDER_FIXED_BY_ENVIRONMENT: "The environment variable {variable} sets the data folder. Remove it "
                                             "and restart the app to choose a folder here.",
    # A notice in the app's info, not an error response: its code travels as `data_folder_problem_code`.
    MessageCode.DATA_FOLDER_UNAVAILABLE: "The data folder {folder} or its database could not be opened, so the app "
                                         "started with the folder below. Connect the drive that holds it and restart "
                                         "the app, or choose a folder with Change folder.",
    MessageCode.FOLDER_NOT_ABSOLUTE: "Enter the full path of a folder, starting with its drive, for example "
                                     "D:\\Finance.",
    MessageCode.FOLDER_IN_PROGRAM: "This folder belongs to the running program and is deleted when it closes. "
                                   "Choose a folder in your user folder or on another drive.",
    MessageCode.FOLDER_UNCHANGED: "The database is already in this folder. Choose another one.",
    MessageCode.FOLDER_NOT_WRITABLE: "This app cannot create or write to {folder}. Choose a folder in your user "
                                     "folder or on a drive you can write to.",
    MessageCode.FOLDER_HAS_DATABASE: "{folder} already holds a database, and moving would overwrite it. Choose "
                                     "another folder, or use the database in that folder.",
    MessageCode.FOLDER_HAS_NO_DATABASE: "{folder} holds no database to use. Move your database there instead.",
    MessageCode.DATABASE_NOT_DASHBOARD: "{path} is not a Finance Dashboard database. Choose the folder that holds "
                                        "the {name} this app created, or move your database there instead",
    MessageCode.DATABASE_MOVE_FAILED: "The database could not be moved ({reason}). The app keeps using {path}. "
                                      "Choose another folder.",
    MessageCode.DATABASE_OPEN_FAILED: "The database could not be opened ({reason}). The app keeps using {path}. "
                                      "Choose another folder.",
}

# How a skipped import line reads in English: its number, then the reason's own template.
LINE_TEMPLATE = "Line {line}: {reason}"


def render(code: MessageCode, params: Params) -> str:
    """The English sentence for `code`: the single place that turns a code and its params into text."""
    return TEMPLATES[code].format(**params)


def render_line(line: int, code: MessageCode, params: Params) -> str:
    return LINE_TEMPLATE.format(line=line, reason=render(code, params))


class AppError(Exception):
    """An error the API answers with `status`, its English text as `detail` and `code` + `params` beside it.
    `str(error)` is that English text, so an existing `except` that shows it keeps working."""
    status = 400

    def __init__(self, code: MessageCode, **params: str | int | float):
        self.code, self.params = code, params
        super().__init__(render(code, params))


class BadRequest(AppError):
    status = 400


class Unprocessable(AppError):
    status = 422


class NotFound(AppError, LookupError):
    status = 404


class Conflict(AppError, ValueError):
    status = 409
