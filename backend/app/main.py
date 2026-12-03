"""HTTP API and same-origin serving of the built UI, loopback only.

Privacy guards live here: a Content-Security-Policy that lets the page talk to
nothing but this server, a Host allow-list against DNS rebinding, an Origin
check so another web page open in a browser cannot write to the local API, and
a per-start session cookie so another program on this PC cannot use it at all.
"""
from __future__ import annotations

import base64
import binascii
from collections.abc import Callable
import csv
from dataclasses import asdict
from datetime import date
import hmac
import io
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import threading
from types import SimpleNamespace
from urllib.parse import urlencode, urlsplit

from fastapi import Depends, FastAPI, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as HttpError

from . import models, recurring, rules
from .camt import is_xml, parse_camt
from .csv_import import date_range, parse_csv
from .csv_mapping import Assignment, fits, layout_of, parse_mapped
from .messages import AppError, BadRequest, Conflict, MessageCode, NotFound, Unprocessable, render
from .paths import (DATABASE_NAME, ENVIRONMENT_OVERRIDE, DataLocation, checked_folder, data_folder, data_location,
                    keep_database_private, keep_private, same_folder, save_folder)
from .store import AccountChoice, Store

VERSION = "1.1.0"
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; connect-src 'self'; img-src 'self' data: blob:; font-src 'self' data:; "
    "style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)
# Host and Origin checks stop other web pages, but not another program on this PC (another Windows
# user included), which sends neither. Each start makes a secret token; only a window opened through
# the session link holds it, as a cookie.
SESSION_COOKIE = "fd_session"
SESSION_PATH = "/api/session"
SESSION_TOKEN_VARIABLE = "FINANCE_DASHBOARD_SESSION_TOKEN"
SESSION_MISSING = render(MessageCode.SESSION_MISSING, {})
# Statuses that carry the body of models.ApiError; the contract lists them on every route so the
# generated client types the error's `code`.
ERROR_STATUSES = (400, 401, 403, 404, 409, 422)
PREVIEW_SAMPLE_ROWS = 8
# Rejected lines the preview quotes; skipped_count carries how many there are in all.
SKIPPED_EXAMPLES = 20
# Spreadsheets run a cell that starts with one of these as a formula (OWASP "CSV injection"), and
# payee and purpose texts are written by whoever sent the money.
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def as_text(value: str) -> str:
    """A text cell for the CSV export that a spreadsheet shows instead of evaluating."""
    return f"'{value}" if value.startswith(FORMULA_START) else value


def decimal_comma(cents: int) -> str:
    """An amount cell of the CSV export, "-12,34", as German banks write their own exports."""
    return f"{cents / 100:.2f}".replace(".", ",")


UNCATEGORISED_FILTER = -1  # the page's id for "no category" in a category filter (frontend lib/stats.ts)


def export_part_filter(selection: models.ExportSelection) -> Callable[[int | None], bool] | None:
    """Which parts of a split booking the page's category filter selects, as the page itself counts them
    (frontend `matchedCents`): inside the chosen categories, and uncategorised when that filter is on.
    None when the page filters by no category, so every part is written."""
    if selection.categories is None and not selection.uncategorised:
        return None
    chosen = None if selection.categories is None else set(selection.categories)

    def selects(category_id: int | None) -> bool:
        key = UNCATEGORISED_FILTER if category_id is None else category_id
        return (chosen is None or key in chosen) and (not selection.uncategorised or key == UNCATEGORISED_FILTER)
    return selects


def error_response(status: int, code: MessageCode, detail=None, **params) -> JSONResponse:
    """The body every error answers with: the English `detail` (rendered from the code's template unless
    given), then `code` and `params` for the UI to translate."""
    return JSONResponse({"detail": render(code, params) if detail is None else detail,
                         "code": code, "params": params}, status_code=status)


def failing_fields(problems: list[dict]) -> str:
    """The fields a rejected request got wrong, each once in the order met, as "name, color". `loc` starts
    with where the value came from (body, query, path); a list item's position is left out. A problem that
    names no field (a body that is not JSON at all) falls back to that origin."""
    names = {".".join(str(part) for part in problem["loc"][1:] if not isinstance(part, int))
             or str(problem["loc"][0]): None for problem in problems if problem["loc"]}
    return ", ".join(names)


def decode_upload(upload: models.CsvUpload) -> bytes:
    try:
        return base64.b64decode(upload.content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise BadRequest(MessageCode.UPLOAD_UNREADABLE) from None


def assignment_of(mapping: models.ColumnMapping) -> Assignment:
    return Assignment(dict(mapping.columns), mapping.month_first, mapping.invert, mapping.currency)


def parse_upload(upload: models.CsvUpload):
    """The file's bookings, from the parser its content calls for: a CAMT.053 statement is XML, and a CSV
    layout no profile recognises reads through the owner's column assignment. Chosen here, not in
    csv_import, because camt and csv_mapping build csv_import's rows; the reverse import would be a cycle."""
    content = decode_upload(upload)
    if is_xml(content):
        result = parse_camt(content)
    elif upload.mapping:
        result = parse_mapped(content, upload.file_name, assignment_of(upload.mapping))
    else:
        result = parse_csv(content, upload.file_name, invert=upload.invert)
    if not result.rows and result.pending:
        raise Unprocessable(MessageCode.ONLY_PENDING_TRANSACTIONS, pending=result.pending)
    if not result.rows:
        raise Unprocessable(MessageCode.NO_BOOKED_TRANSACTIONS)
    return result


def account_choice(upload: models.CsvUpload, accounts: list) -> AccountChoice | None:
    """The name and kind the owner set in the preview. Only a file with one account offers them."""
    if not (upload.account_name or upload.account_kind) or len(accounts) != 1:
        return None
    return AccountChoice(accounts[0].key, upload.account_name, upload.account_kind)


def same_token(offered: str | None, session_token: str) -> bool:
    # Bytes, because compare_digest refuses a str with non-ASCII characters, and a cookie may hold any.
    return offered is not None and hmac.compare_digest(offered.encode(), session_token.encode())


def session_url(origin: str, session_token: str) -> str:
    """The link that opens the app: it trades the token for the session cookie."""
    return f"{origin}{SESSION_PATH}?{urlencode({'token': session_token})}"


def create_app(data_dir: Path | None = None, allowed_hosts: tuple[str, ...] = LOOPBACK_HOSTS,
               session_token: str | None = None) -> FastAPI:
    """With a session token, every API request must carry it as a cookie; without one (tests) the API is open."""
    app = FastAPI(title="Finance Dashboard", version=VERSION,
                  responses={status: {"model": models.ApiError} for status in ERROR_STATUSES})
    state = SimpleNamespace(store=None, location=None, own_folder=None)
    opening = threading.Lock()

    def secure(database: Path) -> None:
        """Limit the database to the owner. The app's own folder is limited as a whole, so every file
        SQLite adds beside the database inherits that; a folder the owner chose in Settings may hold
        other people's files, so there only the database's own files change."""
        if same_folder(database.parent, state.own_folder):
            keep_private(database.parent)
        else:
            keep_database_private(database)

    def store() -> Store:
        # Opened on first use so exporting the OpenAPI contract never creates a database.
        # The page's first requests arrive in parallel on FastAPI's thread pool; without the
        # lock each opened its own Store, and one start could answer from two databases.
        if state.store is None:
            with opening:
                if state.store is None:
                    state.own_folder = data_dir or data_folder()
                    location = DataLocation(data_dir) if data_dir else data_location(lambda: state.own_folder)
                    location.folder.mkdir(parents=True, exist_ok=True)
                    secure(location.folder / DATABASE_NAME)
                    state.store = Store(location.folder / DATABASE_NAME)
                    state.location = location
        return state.store

    def describe(data: Store) -> dict:
        problem, problem_code, problem_params = None, None, {}
        if state.location.unavailable:
            problem_code = MessageCode.DATA_FOLDER_UNAVAILABLE
            problem_params = {"folder": str(state.location.unavailable)}
            problem = render(problem_code, problem_params)
        return {"version": VERSION, "data_folder": str(data.path.parent), "database_file": str(data.path),
                "database_id": data.database_id(), "data_folder_fixed": state.location.fixed, "data_folder_problem": problem,
                "data_folder_problem_code": problem_code, "data_folder_problem_params": problem_params,
                **data.counts()}

    @app.middleware("http")
    async def privacy_guard(request: Request, call_next):
        if urlsplit("//" + request.headers.get("host", "")).hostname not in allowed_hosts:
            return error_response(403, MessageCode.HOST_REFUSED)
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD", "OPTIONS") and origin and \
                origin.split("://", 1)[-1] != request.headers.get("host"):
            return error_response(403, MessageCode.ORIGIN_REFUSED)
        is_api = request.url.path.startswith("/api/")
        # The UI files hold no data, so only the API asks for the session cookie.
        if session_token and is_api and request.url.path != SESSION_PATH and \
                not same_token(request.cookies.get(SESSION_COOKIE), session_token):
            response = error_response(401, MessageCode.SESSION_MISSING)
        else:
            response = await call_next(request)
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if is_api:
            # The window keeps a browser profile on disk; its HTTP cache must not hold bookings.
            response.headers["Cache-Control"] = "no-store"
        return response

    if session_token:
        @app.get(SESSION_PATH, include_in_schema=False)
        def open_session(token: str = ""):
            if not same_token(token, session_token):
                return error_response(401, MessageCode.SESSION_MISSING)
            # 303 to "/" takes the token out of the address bar. No expiry: the cookie ends with the window.
            response = RedirectResponse("/", status_code=303)
            response.set_cookie(SESSION_COOKIE, session_token, httponly=True, samesite="strict", path="/")
            return response

    @app.exception_handler(AppError)
    async def app_error(_request, error: AppError):
        return error_response(error.status, error.code, str(error), **error.params)

    @app.exception_handler(RequestValidationError)
    async def request_invalid(_request, error: RequestValidationError):
        # FastAPI's own `detail` (the list of problems) stays as it was.
        return error_response(422, MessageCode.REQUEST_INVALID, jsonable_encoder(error.errors()),
                              fields=failing_fields(error.errors()))

    @app.exception_handler(HttpError)
    async def request_failed(_request, error: HttpError):
        # An unknown route or method: Starlette's own text stays as `detail`.
        return JSONResponse({"detail": error.detail, "code": MessageCode.REQUEST_FAILED,
                             "params": {"status": error.status_code}},
                            status_code=error.status_code, headers=error.headers)

    db = Depends(store)

    @app.get("/api/info", operation_id="getInfo", response_model=models.AppInfo)
    def info(data: Store = db):
        return describe(data)

    @app.put("/api/data/folder", operation_id="changeDataFolder", response_model=models.AppInfo)
    def change_data_folder(change: models.DataFolderChange, data: Store = db):
        if state.location.fixed:
            raise Conflict(MessageCode.FOLDER_FIXED_BY_ENVIRONMENT, variable=ENVIRONMENT_OVERRIDE)
        folder = checked_folder(change.folder, data.path.parent)
        target = folder / DATABASE_NAME
        # A move into a folder that already holds a database is refused by move_to's Conflict (409):
        # checked here first, another app instance could still take the folder before the copy.
        if change.mode == "use" and not target.is_file():
            raise Unprocessable(MessageCode.FOLDER_HAS_NO_DATABASE, folder=str(folder))
        try:
            (data.move_to if change.mode == "move" else data.use)(target, lambda: save_folder(folder), secure)
        except (OSError, sqlite3.Error) as error:
            failed = MessageCode.DATABASE_MOVE_FAILED if change.mode == "move" else MessageCode.DATABASE_OPEN_FAILED
            raise Unprocessable(failed, reason=str(error), path=str(data.path)) from None
        state.location = DataLocation(folder)
        return describe(data)

    # --- imports -------------------------------------------------------------

    @app.post("/api/imports/preview", operation_id="previewImport", response_model=models.ImportPreview)
    def preview_import(upload: models.CsvUpload, data: Store = db):
        result = parse_upload(upload)
        # A booking stored under an earlier identity of its row counts as already imported, as the import finds it.
        matches = data.match(result.rows, result.accounts)
        known = {row.fingerprint for row, match in zip(result.rows, matches) if match}
        existing = {item["key"]: item for item in data.list_accounts()}
        # A known account shows the name and kind the owner already gave it; one the import creates in place
        # of an account it replaces shows what it takes over, decided as the import decides it.
        named = {key: carried._asdict() for key, carried in data.carried(result.rows, matches, result.accounts).items()}
        named.update({key: {field: item[field] for field in ("name", "kind")} for key, item in existing.items()})
        first, last = date_range(result.rows)
        newest = sorted(result.rows, key=lambda row: row.booking_date, reverse=True)[:PREVIEW_SAMPLE_ROWS]
        duplicates = sum(row.fingerprint in known for row in result.rows)
        return {
            "file_name": upload.file_name, "format": result.format, "rows_total": len(result.rows),
            "rows_new": len(result.rows) - duplicates, "rows_duplicate": duplicates,
            "new_fingerprints": [row.fingerprint for row in result.rows if row.fingerprint not in known],
            "pending": result.pending,
            "first_date": first and first.isoformat(), "last_date": last and last.isoformat(),
            "accounts": [{**asdict(account), **named.get(account.key, {}), "known": account.key in existing}
                         for account in result.accounts],
            "invertible": result.invertible,
            "inverted": result.inverted,
            "skipped": result.skipped[:SKIPPED_EXAMPLES],
            "skipped_details": [asdict(item) for item in result.skipped_details[:SKIPPED_EXAMPLES]],
            "skipped_count": len(result.skipped),
            "sample": [{"booking_date": row.booking_date, "counterparty": row.counterparty, "purpose": row.purpose,
                        "amount_cents": row.amount_cents, "currency": row.currency,
                        "duplicate": row.fingerprint in known} for row in newest],
            "mapping_notes": result.notes,
        }

    @app.post("/api/imports", operation_id="createImport", response_model=models.ImportRecord)
    def create_import(upload: models.CsvUpload, data: Store = db):
        result = parse_upload(upload)
        record = data.add_import(upload.file_name, result.format, result.rows, result.accounts,
                                 account_choice(upload, result.accounts))
        if upload.mapping and result.layout:
            # Saved once the import worked, so the next export of this layout is read the same way.
            data.save_column_mapping(result.layout, upload.mapping.model_dump())
        return record

    @app.post("/api/imports/layout", operation_id="readImportLayout", response_model=models.ImportLayout)
    def read_import_layout(upload: models.CsvUpload, data: Store = db):
        """The columns of a CSV file the preview did not recognise, and the assignment saved for them."""
        content = decode_upload(upload)
        if is_xml(content):
            return {"columns": [], "saved": None, "suggested": {}}  # a statement has fields, not columns
        layout = layout_of(content)
        saved = data.column_mapping(layout.key)
        try:
            # Checked again on reuse: a saved assignment an older version wrote may no longer be valid.
            saved = models.ColumnMapping.model_validate(saved) if saved else None
        except ValueError:
            saved = None
        if saved and not fits(layout, saved.columns):
            saved = None
        return {"columns": [asdict(item) for item in layout.columns], "saved": saved, "suggested": layout.suggested}

    # --- accounts ------------------------------------------------------------

    @app.get("/api/accounts", operation_id="listAccounts", response_model=list[models.Account])
    def list_accounts(data: Store = db):
        return data.list_accounts()

    @app.put("/api/accounts", operation_id="updateAccount", response_model=models.Account)
    def update_account(change: models.AccountUpdate, data: Store = db):
        return data.update_account(change.key, change.name, change.kind)

    @app.get("/api/imports", operation_id="listImports", response_model=list[models.ImportRecord])
    def list_imports(data: Store = db):
        return data.list_imports()

    @app.delete("/api/imports/{import_id}", operation_id="deleteImport", status_code=204)
    def delete_import(import_id: int, data: Store = db):
        data.delete_import(import_id)

    # --- transactions --------------------------------------------------------

    @app.get("/api/transactions", operation_id="listTransactions", response_model=list[models.Transaction])
    def list_transactions(data: Store = db):
        return data.list_transactions()

    # Excluding defaults leaves `skipped` out while it is 0, so an edit without split bookings answers as before.
    @app.patch("/api/transactions", operation_id="updateTransactions", response_model=models.UpdateResult,
               response_model_exclude_defaults=True)
    def update_transactions(change: models.TransactionUpdate, data: Store = db):
        skipped: list[int] = []
        updated = data.update_transactions(change.ids, category_id=change.category_id,
                                           set_category=change.set_category, add_tags=change.add_tags,
                                           remove_tags=change.remove_tags, note=change.note, skipped=skipped)
        return {"updated": updated, "skipped": len(skipped)}

    @app.put("/api/transactions/{transaction_id}/split", operation_id="splitTransaction", status_code=204)
    def split_transaction(transaction_id: int, split: models.SplitInput, data: Store = db):
        data.set_split(transaction_id, [(part.category_id, part.amount_cents) for part in split.parts])

    @app.delete("/api/transactions/{transaction_id}/split", operation_id="removeTransactionSplit", status_code=204)
    def remove_transaction_split(transaction_id: int, data: Store = db):
        data.remove_split(transaction_id)

    def csv_download(items: list[dict], data: Store, file_stem: str,
                     part_filter: Callable[[int | None], bool] | None = None) -> Response:
        """The CSV of `items` in the order given: the one formatter behind both exports, so a spreadsheet
        sees the same columns, decimal commas and formula guards whichever button produced the file.
        A split booking takes one row per part, with that part's category and amount; every row names
        its booking's id and whole amount, so the parts of one booking add up to it again.
        `part_filter` keeps only the parts whose category it accepts (a category-filtered page); a booking
        without parts always keeps its one row, as the page lists it whole."""
        categories = {item["id"]: item["name"] for item in data.list_categories()}
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(["Date", "Account", "Counterparty", "Counterparty IBAN", "Booking text", "Purpose",
                         "Amount", "Currency", "Category", "Tags", "Note", "Booking ID", "Booking amount"])
        for item in items:
            # Every text column is guarded, the account and currency too: both come from the imported file.
            texts = [as_text(value) for value in (item["account_iban"], item["counterparty"],
                                                  item["counterparty_iban"], item["booking_text"], item["purpose"])]
            parts = item["splits"] or [{"category_id": item["category_id"], "amount_cents": item["amount_cents"]}]
            if part_filter and item["splits"]:
                parts = [part for part in parts if part_filter(part["category_id"])]
            for part in parts:
                writer.writerow([item["booking_date"], *texts, decimal_comma(part["amount_cents"]),
                                 as_text(item["currency"]), as_text(categories.get(part["category_id"], "")),
                                 as_text(", ".join(item["tags"])), as_text(item["note"]), item["id"],
                                 decimal_comma(item["amount_cents"])])
        name = f"{file_stem}-{date.today().isoformat()}.csv"
        # A BOM makes Excel read the export as UTF-8 instead of the system code page.
        return Response("﻿" + buffer.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/export", operation_id="exportTransactions", response_class=Response,
             responses={200: {"content": {"text/csv": {}}}})
    def export_transactions(data: Store = db):
        return csv_download(list(reversed(data.list_transactions())), data, "finance-dashboard-export")

    @app.post("/api/export", operation_id="exportTransactionSelection", response_class=Response,
              responses={200: {"content": {"text/csv": {}}}})
    def export_transaction_selection(selection: models.ExportSelection, data: Store = db):
        """Exactly the bookings the Transactions page shows, in its order. The ids travel in the body, never
        in the address, and one that no longer exists refuses the whole export instead of dropping its row.
        The refusal says how many are gone when only some are, so the owner can tell a stale page from an
        emptied one."""
        by_id = {item["id"]: item for item in data.list_transactions()}
        ids = list(dict.fromkeys(selection.ids))
        missing = sum(booking_id not in by_id for booking_id in ids)
        if missing == len(ids):
            raise NotFound(MessageCode.BOOKINGS_NOT_FOUND)
        if missing:
            raise NotFound(MessageCode.BOOKINGS_PARTLY_MISSING, missing=missing)
        return csv_download([by_id[booking_id] for booking_id in ids], data, "finance-dashboard-results",
                            part_filter=export_part_filter(selection))

    # --- categories ----------------------------------------------------------

    @app.get("/api/categories", operation_id="listCategories", response_model=list[models.Category])
    def list_categories(data: Store = db):
        return data.list_categories()

    @app.post("/api/categories", operation_id="createCategory", response_model=models.Category)
    def create_category(values: models.CategoryInput, data: Store = db):
        return data.save_category(values.model_dump())

    @app.put("/api/categories/{category_id}", operation_id="updateCategory", response_model=models.Category)
    def update_category(category_id: int, values: models.CategoryInput, data: Store = db):
        return data.save_category(values.model_dump(), category_id)

    @app.delete("/api/categories/{category_id}", operation_id="deleteCategory", status_code=204)
    def delete_category(category_id: int, data: Store = db):
        data.delete_category(category_id)

    # --- monthly spending targets ----------------------------------------------

    @app.get("/api/targets", operation_id="listSpendingTargets", response_model=list[models.SpendingTarget])
    def list_targets(data: Store = db):
        return data.list_targets()

    @app.put("/api/targets", operation_id="setSpendingTarget", response_model=models.SpendingTarget)
    def set_target(target: models.SpendingTarget, data: Store = db):
        return data.set_target(target.category_id, target.month, target.amount_cents)

    @app.delete("/api/targets/{category_id}/{month}", operation_id="deleteSpendingTarget", status_code=204)
    def delete_target(category_id: int, month: models.Month, data: Store = db):
        data.delete_target(category_id, month)

    # --- rules ---------------------------------------------------------------

    @app.get("/api/rules", operation_id="listRules", response_model=list[models.Rule])
    def list_rules(data: Store = db):
        return data.list_rules()

    def checked(values: models.RuleInput, data: Store) -> dict:
        if values.match_type == "regex" and (
                problem := rules.regex_error(values.pattern)
                or rules.slow_regex_error(values.pattern, values.field, data.stored_transactions())):
            raise problem
        return values.model_dump()

    @app.post("/api/rules", operation_id="createRule", response_model=models.Rule)
    def create_rule(values: models.RuleInput, data: Store = db):
        return data.save_rule(checked(values, data))

    @app.put("/api/rules/{rule_id}", operation_id="updateRule", response_model=models.Rule)
    def update_rule(rule_id: int, values: models.RuleInput, data: Store = db):
        return data.save_rule(checked(values, data), rule_id)

    @app.delete("/api/rules/{rule_id}", operation_id="deleteRule", status_code=204)
    def delete_rule(rule_id: int, data: Store = db):
        data.delete_rule(rule_id)

    @app.post("/api/rules/test", operation_id="testRule", response_model=models.RuleTestResult)
    def test_rule(values: models.RuleInput, data: Store = db):
        candidate = rules.Rule(id=0, **{**checked(values, data), "tags": tuple(values.tags)})
        found = rules.matching(candidate, data.stored_transactions())
        names = sorted({item.counterparty or item.purpose[:40] for item in found})
        return {"matches": len(found), "sample": names[:12]}

    # --- tags ----------------------------------------------------------------

    @app.get("/api/tags", operation_id="listTags", response_model=list[models.TagSummary])
    def list_tags(data: Store = db):
        return data.list_tags()

    @app.post("/api/tags/rename", operation_id="renameTag", status_code=204)
    def rename_tag(change: models.TagRename, data: Store = db):
        data.rename_tag(change.old, change.new)

    # ":path" because a tag may contain "/" ("Urlaub 2025/26"): the client sends it as %2F, and the
    # router matches the decoded path, where a plain parameter stops at the slash (405).
    @app.delete("/api/tags/{tag:path}", operation_id="deleteTag", status_code=204)
    def delete_tag(tag: str, data: Store = db):
        data.delete_tag(tag)

    # --- recurring -----------------------------------------------------------

    @app.get("/api/recurring", operation_id="listRecurring", response_model=list[models.RecurringSeries])
    def list_recurring(account: str | None = None, data: Store = db):
        saved = data.recurring_statuses()
        found = detect_recurring(data, account)
        return [{**series.__dict__, "status": recurring.status_of(series, saved)} for series in found]

    def detect_recurring(data: Store, account: str | None):
        """Series from every booking, or from the bookings of one account when `account` names it:
        count, typical amount and cadence then describe that account's payments alone."""
        bookings = data.stored_transactions()
        if not account:
            return recurring.detect(bookings)
        ids = {row["id"] for row in data.query("SELECT id FROM transactions WHERE account_iban = ?", (account,))}
        return recurring.detect([item for item in bookings if item.id in ids], scope=account)

    @app.put("/api/recurring/status", operation_id="setRecurringStatus", status_code=204)
    def set_recurring_status(change: models.RecurringStatusInput, data: Store = db):
        series = next((item for item in detect_recurring(data, change.account) if item.key == change.key), None)
        if series is None:
            raise NotFound(MessageCode.RECURRING_NOT_FOUND)
        data.set_recurring_status(change.key, change.status, series.transaction_ids)

    @app.delete("/api/data", operation_id="resetData", status_code=204)
    def reset_data(data: Store = db):
        data.reset()

    if DIST.is_dir():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
    return app


def app_from_environment() -> FastAPI:
    """The app `uvicorn backend.app.main:app` serves. `--reload` re-imports this module in a fresh
    process, so the token travels in the environment; without one, no entry point serves data unguarded."""
    session_token = os.environ.get(SESSION_TOKEN_VARIABLE)
    if not session_token:
        session_token = secrets.token_urlsafe(32)
        print(f"Open {session_url('http://127.0.0.1:<port>', session_token)} to use the app.", file=sys.stderr)
    return create_app(session_token=session_token)


def __getattr__(name: str):
    # Built on first access, not on import: the packaged window and the tests import this module
    # for create_app, and must neither build a second app nor print a token they never use.
    if name != "app":
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    globals()["app"] = served = app_from_environment()
    return served
