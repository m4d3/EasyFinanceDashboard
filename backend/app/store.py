"""SQLite persistence for imported transactions, categories, rules and tags.

The database lives in the app's own data folder. Imported CSV files are read
once from the uploaded bytes and never referenced again, so the originals stay
untouched. One connection behind a lock: the app has exactly one user, and
FastAPI runs sync routes on a thread pool.
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import sqlite3
import threading
from types import SimpleNamespace
from typing import NamedTuple
import uuid

from . import defaults, recurring, transfers
from .csv_import import (STORED_CURRENCY, AccountInfo, ParsedRow, earlier_fingerprints, fingerprint,
                         legacy_fingerprint, normalise_currency)
from .messages import Conflict, MessageCode, NotFound, Unprocessable
from .paths import private_journal
from .rules import Rule, RuleSet

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS imports (
  id INTEGER PRIMARY KEY, file_name TEXT NOT NULL, imported_at TEXT NOT NULL, format TEXT NOT NULL,
  rows_total INTEGER NOT NULL, rows_new INTEGER NOT NULL, first_date TEXT, last_date TEXT);
CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, grp TEXT NOT NULL DEFAULT 'Other',
  color TEXT NOT NULL DEFAULT '#8a8f98', excluded INTEGER NOT NULL DEFAULT 0, role TEXT,
  seed_key TEXT, group_key TEXT);
CREATE TABLE IF NOT EXISTS transactions (
  id INTEGER PRIMARY KEY, fingerprint TEXT NOT NULL UNIQUE,
  import_id INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE,
  account_iban TEXT NOT NULL, account_name TEXT NOT NULL, booking_date TEXT NOT NULL, value_date TEXT NOT NULL,
  counterparty TEXT NOT NULL, counterparty_iban TEXT NOT NULL, counterparty_bic TEXT NOT NULL,
  booking_text TEXT NOT NULL, purpose TEXT NOT NULL, amount_cents INTEGER NOT NULL, currency TEXT NOT NULL,
  balance_cents INTEGER, bank_note TEXT NOT NULL, creditor_id TEXT NOT NULL, mandate_ref TEXT NOT NULL,
  category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
  category_manual INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS transactions_date ON transactions(booking_date);
CREATE TABLE IF NOT EXISTS transaction_tags (
  transaction_id INTEGER NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  tag TEXT NOT NULL, manual INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (transaction_id, tag));
CREATE TABLE IF NOT EXISTS rules (
  id INTEGER PRIMARY KEY, pattern TEXT NOT NULL, field TEXT NOT NULL DEFAULT 'any',
  match_type TEXT NOT NULL DEFAULT 'contains', direction TEXT NOT NULL DEFAULT 'any',
  category_id INTEGER REFERENCES categories(id) ON DELETE CASCADE, tags TEXT NOT NULL DEFAULT '[]',
  position INTEGER NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS recurring_status (
  key TEXT PRIMARY KEY, status TEXT NOT NULL, fingerprints TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS accounts (
  key TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'checking', bank TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS column_mappings (layout TEXT PRIMARY KEY, mapping TEXT NOT NULL);
"""
TRANSACTION_COLUMNS = ("account_iban", "account_name", "booking_date", "value_date", "counterparty",
                       "counterparty_iban", "counterparty_bic", "booking_text", "purpose", "amount_cents",
                       "currency", "balance_cents", "bank_note", "creditor_id", "mandate_ref")
# Categories with how many bookings each holds; callers add WHERE / ORDER BY. A split booking counts
# under the categories of its parts, not under the category its whole carries (Store.set_split).
CATEGORY_QUERY = ("SELECT *, (SELECT COUNT(*) FROM transactions WHERE (category_id = categories.id AND id NOT IN "
                  "(SELECT transaction_id FROM transaction_splits)) OR id IN (SELECT transaction_id FROM "
                  "transaction_splits WHERE category_id = categories.id)) AS transaction_count FROM categories")
# Every database this app ever wrote has these tables: the first release (commit 5bc22a8) created
# them all, and Store._migrate adds whatever came later.
DASHBOARD_TABLES = frozenset({"imports", "categories", "transactions", "transaction_tags", "rules",
                              "recurring_status", "meta"})


class NotADashboard(Unprocessable, sqlite3.DatabaseError):
    """The file is a database, but not this app's."""


def read_only_uri(path: Path) -> str:
    """The SQLite URI that opens `path` read-only. Path.as_uri() writes a UNC path as
    file://server/share/..., and SQLite rejects that authority; it takes the share after four slashes
    (file:////server/share/...). A local or mapped-drive path (file:///C:/...) is already valid."""
    uri = path.as_uri()
    if not uri.startswith("file:///"):
        uri = "file:////" + uri[len("file://"):]
    return f"{uri}?mode=ro"


def check_dashboard(path: Path) -> None:
    """Raise NotADashboard unless `path` holds this app's database, of this version or an older one.
    Read-only: Store() creates the dashboard's tables in any SQLite file it opens."""
    with closing(sqlite3.connect(read_only_uri(path), uri=True)) as db:
        tables = {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        # Seeded when the app created it; a file that only borrowed the table names was not.
        seeded = DASHBOARD_TABLES <= tables and db.execute("SELECT 1 FROM meta WHERE key = 'seeded'").fetchone()
    if not seeded:
        raise NotADashboard(MessageCode.DATABASE_NOT_DASHBOARD, path=str(path), name=path.name)


@dataclass(frozen=True)
class AccountChoice:
    """The owner's name and kind for an imported account; None keeps what is stored or detected."""
    key: str
    name: str | None
    kind: str | None


@dataclass(frozen=True)
class StoredTransaction:
    """The fields rules and recurring detection read; satisfies both protocols."""
    id: int
    booking_date: str
    amount_cents: int
    currency: str
    counterparty: str
    counterparty_iban: str
    purpose: str
    booking_text: str
    creditor_id: str
    mandate_ref: str
    category_id: int | None


def keep_as_is(_database: Path) -> None:
    """The default `secure` step: the database keeps the permissions it has."""


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        try:
            self._db.row_factory = sqlite3.Row
            self._db.executescript(SCHEMA)
            self._seed()
            self._migrate()
        except BaseException:
            # An open handle keeps Windows from deleting a file the owner chose but cannot use.
            self._db.close()
            raise

    def close(self):
        self._db.close()

    def use(self, path: Path, keep: Callable[[], None], secure: Callable[[Path], None] = keep_as_is) -> None:
        """Continue on this app's database at `path`; anything else raises NotADashboard untouched.
        `secure` then limits who may open it, and `keep` saves that choice. If any step fails, the
        current file stays in use. Every other request waits on the lock until this returns."""
        with self._lock:
            check_dashboard(path)
            secure(path)
            opened = Store(path)
            previous, old_path = self._db, self.path
            self._db, self.path = opened._db, path
            try:
                keep()
            except BaseException:
                self._db.close()
                self._db, self.path = previous, old_path
                raise
            previous.close()

    def move_to(self, path: Path, keep: Callable[[], None], secure: Callable[[Path], None] = keep_as_is) -> None:
        """Copy the database to the new file `path`, continue on the copy and delete the old file.
        `secure` limits who may open the new file while it is still empty. Until the copy is in use and
        `keep` has saved the choice, the old file stays untouched. Conflict when `path` exists."""
        with self._lock:
            old_path = self.path
            try:
                # Created exclusively, so the file is this attempt's alone. A check before the copy let
                # two app instances (each with its own lock) both find the folder free; the second one
                # overwrote the first one's database, or deleted it on failure.
                os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            except FileExistsError:
                raise Conflict(MessageCode.FOLDER_HAS_DATABASE, folder=str(path.parent)) from None
            try:
                secure(path)
                copy = sqlite3.connect(path)
                try:
                    # The backup API copies a consistent snapshot even of a database in use.
                    self._db.backup(copy)
                    problem = copy.execute("PRAGMA integrity_check").fetchone()[0]
                finally:
                    copy.close()
                if problem != "ok":
                    raise sqlite3.DatabaseError(f"The copy in {path.parent} is damaged: {problem}")
                self.use(path, keep)
            except BaseException:
                # Only this attempt created `path`, so it and the journal SQLite kept beside it are ours.
                remove_database(path)
                raise
            remove_database(old_path)

    @contextmanager
    def transaction(self):
        with self._lock, private_journal(self.path):
            self._db.execute("BEGIN")
            try:
                yield self._db
                self._db.execute("COMMIT")
            except BaseException:
                # A COMMIT that failed (another program still reading the file) leaves the transaction
                # open on this one shared connection, and every later BEGIN failed.
                # Some errors end it themselves; then a ROLLBACK would fail and hide the caller's error.
                if self._db.in_transaction:
                    try:
                        self._db.execute("ROLLBACK")
                    except sqlite3.Error as error:
                        logging.getLogger(__name__).warning("Could not roll back a failed write: %s", error)
                raise

    def query(self, sql: str, parameters=()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, parameters).fetchall()

    def _seed(self):
        if self.query("SELECT 1 FROM meta WHERE key = 'seeded'"):
            return
        with self.transaction() as db:
            for name, group, color, excluded in defaults.CATEGORIES:
                db.execute("INSERT OR IGNORE INTO categories (name, grp, color, excluded, role, seed_key, group_key) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?)", (name, group, color, int(excluded), defaults.ROLES.get(name),
                                                            defaults.CATEGORY_KEYS[name], defaults.GROUP_KEYS[group]))
            ids = {row["name"]: row["id"] for row in db.execute("SELECT id, name FROM categories")}
            for position, (category, field, pattern, direction) in enumerate(defaults.RULES):
                db.execute("INSERT INTO rules (pattern, field, direction, category_id, position) VALUES (?, ?, ?, ?, ?)",
                           (pattern, field, direction, ids[category], position))
            db.execute("INSERT INTO meta (key, value) VALUES ('seeded', '1')")

    def _migrate(self):
        """Bring a database written by an older version up to date; every step is idempotent."""
        with self.transaction() as db:
            # Before the accounts table, every account was a checking account named in its bookings.
            db.execute("INSERT OR IGNORE INTO accounts (key, name, kind) "
                       "SELECT account_iban, MAX(account_name), 'checking' FROM transactions GROUP BY account_iban")
            # The keys a reimport moved an account's bookings away from (follow_moved_accounts); a database
            # from before that keeps none, as no move told it.
            if "moved_from" not in table_columns(db, "accounts"):
                db.execute("ALTER TABLE accounts ADD COLUMN moved_from TEXT NOT NULL DEFAULT '[]'")
            if "role" not in table_columns(db, "categories"):
                db.execute("ALTER TABLE categories ADD COLUMN role TEXT")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS categories_role ON categories(role)")
            for column in ("seed_key", "group_key"):
                if column not in table_columns(db, "categories"):
                    db.execute(f"ALTER TABLE categories ADD COLUMN {column} TEXT")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS categories_seed_key ON categories(seed_key)")
            if not db.execute("SELECT 1 FROM meta WHERE key = 'card_settlement'").fetchone():
                name, group, color, excluded = defaults.CARD_SETTLEMENT_CATEGORY
                db.execute("INSERT OR IGNORE INTO categories (name, grp, color, excluded, role, seed_key, group_key) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?)", (name, group, color, int(excluded), defaults.ROLES[name],
                                                            defaults.CATEGORY_KEYS[name], defaults.GROUP_KEYS[group]))
                db.execute("INSERT INTO meta (key, value) VALUES ('card_settlement', '1')")
            if not db.execute("SELECT 1 FROM meta WHERE key = 'category_seed_keys'").fetchone():
                # Once only, like the roles above: a category whose name AND group still read as a starter
                # one is that starter category. Later, a rename clears the key for good, and a category
                # the owner creates under a starter's name is theirs, so no later start may key it again.
                # BINARY: the name column is NOCASE, and "salary" is not the seed text "Salary".
                for name, group, *_ in (*defaults.CATEGORIES, defaults.CARD_SETTLEMENT_CATEGORY):
                    db.execute("UPDATE categories SET seed_key = ?, group_key = ? WHERE name = ? COLLATE BINARY "
                               "AND grp = ? COLLATE BINARY AND seed_key IS NULL",
                               (defaults.CATEGORY_KEYS[name], defaults.GROUP_KEYS[group], name, group))
                db.execute("INSERT INTO meta (key, value) VALUES ('category_seed_keys', '1')")
            if not db.execute("SELECT 1 FROM meta WHERE key = 'category_roles'").fetchone():
                # Before roles, the app found these categories by their default names. Once only, so
                # a category the owner later names like a deleted built-in one stays an ordinary one.
                for name, role in defaults.ROLES.items():
                    db.execute("UPDATE categories SET role = ? WHERE name = ? AND role IS NULL "
                               "AND NOT EXISTS (SELECT 1 FROM categories WHERE role = ?)", (role, name, role))
                db.execute("INSERT INTO meta (key, value) VALUES ('category_roles', '1')")
            # Recurring statuses keep their bookings, so a status survives its series' key changing. By
            # fingerprint, not id: SQLite hands a deleted import's ids to the next import's bookings.
            columns = table_columns(db, "recurring_status")
            if "fingerprints" not in columns:
                db.execute("ALTER TABLE recurring_status ADD COLUMN fingerprints TEXT NOT NULL DEFAULT '[]'")
                if "transaction_ids" in columns:
                    # The saved ids still name the right bookings now, before any later import reuses them.
                    db.execute("UPDATE recurring_status SET fingerprints = (SELECT json_group_array(fingerprint) "
                               "FROM transactions WHERE id IN (SELECT value FROM json_each(transaction_ids)))")
                    db.execute("ALTER TABLE recurring_status DROP COLUMN transaction_ids")
                # A status saved before bookings were kept takes those of the series that has its key today.
                unbooked = [key for (key,) in db.execute("SELECT key FROM recurring_status WHERE fingerprints = '[]'")]
                if unbooked:
                    current = {series.key: series.transaction_ids
                               for series in recurring.detect(self.stored_transactions())}
                    for key in unbooked:
                        db.execute("UPDATE recurring_status SET fingerprints = ? WHERE key = ?",
                                   (json.dumps(self._fingerprints_of(db, current.get(key, []))), key))
                db.execute("DELETE FROM meta WHERE key = 'recurring_ids'")
            # Monthly spending targets came later; a database without them simply has none set. A
            # deleted category takes its targets along, and a rename keeps them (keyed by id).
            db.execute("CREATE TABLE IF NOT EXISTS spending_targets ("
                       "category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE, "
                       "month TEXT NOT NULL, amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0), "
                       "PRIMARY KEY (category_id, month))")
            if not db.execute("SELECT 1 FROM meta WHERE key = 'currency_text'").fetchone():
                # 'currency_identity' marks the first version of this step, which hashed the currency
                # as stored ('€', 'eur') and so kept those bookings from matching their file again.
                hashed_as_stored = bool(db.execute("SELECT 1 FROM meta WHERE key = 'currency_identity'").fetchone())
                migrate_currency_identity(db, hashed_as_stored)
                db.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('currency_identity', '1')")
                db.execute("INSERT INTO meta (key, value) VALUES ('currency_text', '1')")
            # Split bookings came later; a database without the table has none, so every booking keeps its
            # one category. Keyed by the booking's id: a reimport finds the booking by its fingerprint and
            # keeps the id, so the parts stay, and deleting its import takes them along. A deleted
            # category leaves its part uncategorised, so the parts still add up to the booking.
            db.execute("CREATE TABLE IF NOT EXISTS transaction_splits ("
                       "transaction_id INTEGER NOT NULL REFERENCES transactions(id) ON DELETE CASCADE, "
                       "position INTEGER NOT NULL, "
                       "category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL, "
                       "amount_cents INTEGER NOT NULL, PRIMARY KEY (transaction_id, position))")
            # Names this database, whatever folder or file it sits in: the UI keys what it remembers per
            # database (saved views) by it, and a path changes when the owner moves the file.
            db.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('database_id', ?)", (uuid.uuid4().hex,))

    def database_id(self) -> str:
        """The id created once with this database; moving or copying the file keeps it, `reset` keeps it too."""
        return self.query("SELECT value FROM meta WHERE key = 'database_id'")[0]["value"]

    # --- imports -----------------------------------------------------------

    def match(self, rows: list[ParsedRow], accounts: list[AccountInfo] = ()) -> list[StoredMatch | None]:
        """Per row, the stored booking it is, or None for a new one. Read-only, for the preview."""
        with self._lock:
            return match_rows(self._db, rows, accounts)

    def carried(self, rows: list[ParsedRow], matches: list[StoredMatch | None],
                accounts: list[AccountInfo]) -> dict[str, CarriedAccount]:
        """What each account the import of `rows` creates takes over from one it replaces, decided as the
        import decides it (carried_accounts). Read-only, for the preview."""
        with self._lock:
            return carried_accounts(self._db, matches, rows, accounts)

    def add_import(self, file_name: str, file_format: str, rows: list[ParsedRow],
                   accounts: list[AccountInfo] = (), choice: AccountChoice | None = None) -> dict:
        dates = sorted(row.booking_date for row in rows)
        with self.transaction() as db:
            cursor = db.execute(
                "INSERT INTO imports (file_name, imported_at, format, rows_total, rows_new, first_date, last_date) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (file_name, datetime.now().isoformat(timespec="seconds"), file_format, len(rows), 0,
                 dates[0] if dates else None, dates[-1] if dates else None))
            import_id = cursor.lastrowid
            # Matched inside this transaction: a check read before it let two overlapping imports both
            # see a booking as new, and the second one failed.
            matches = match_rows(db, rows, accounts)
            move_bookings(db, [(match, row) for match, row in zip(matches, rows) if match and match.moves], accounts,
                          carried_accounts(db, matches, rows, accounts))
            # The conflict clause stays as the last guard against a booking stored twice.
            columns = ("fingerprint", "import_id", *TRANSACTION_COLUMNS)
            inserted = db.executemany(
                f"INSERT INTO transactions ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))}) "
                "ON CONFLICT (fingerprint) DO NOTHING",
                [(row.fingerprint, import_id, *(getattr(row, name) for name in TRANSACTION_COLUMNS))
                 for match, row in zip(matches, rows) if match is None])
            db.execute("UPDATE imports SET rows_new = ? WHERE id = ?", (inserted.rowcount, import_id))
            # A key every booking moved away from leaves an empty account behind.
            earlier = [account.earlier_key for account in accounts if account.earlier_key]
            db.executemany("DELETE FROM accounts WHERE key = ? AND NOT EXISTS "
                           "(SELECT 1 FROM transactions WHERE account_iban = accounts.key)", [(key,) for key in earlier])
            # A name or kind the owner already chose for an account survives later imports.
            db.executemany("INSERT OR IGNORE INTO accounts (key, name, kind, bank) VALUES (?, ?, ?, ?)",
                           [(account.key, account.name, account.kind, account.bank) for account in accounts])
            if choice:
                # Only what the owner changed in the preview; an untouched field keeps the stored value.
                db.execute("UPDATE accounts SET name = COALESCE(?, name), kind = COALESCE(?, kind) WHERE key = ?",
                           (choice.name, choice.kind, choice.key))
        self.apply_rules()
        return self.get_import(import_id)

    def get_import(self, import_id: int) -> dict:
        rows = self.query("SELECT * FROM imports WHERE id = ?", (import_id,))
        if not rows:
            raise NotFound(MessageCode.IMPORT_NOT_FOUND, import_id=import_id)
        return dict(rows[0])

    def list_imports(self) -> list[dict]:
        return [dict(row) for row in self.query("SELECT * FROM imports ORDER BY id DESC")]

    def delete_import(self, import_id: int):
        self.get_import(import_id)
        with self.transaction() as db:
            db.execute("DELETE FROM imports WHERE id = ?", (import_id,))
            db.execute("DELETE FROM accounts WHERE key NOT IN (SELECT DISTINCT account_iban FROM transactions)")
        self.apply_rules()

    # --- column assignments of unrecognised CSV layouts ----------------------
    # Kept in the database, not the browser: a browser profile outlives a switch to another database
    # in Settings and would offer an assignment from data this database never held.

    def column_mapping(self, layout: str) -> dict | None:
        """The assignment saved for header layout `layout` (csv_mapping.layout_key), unchecked."""
        rows = self.query("SELECT mapping FROM column_mappings WHERE layout = ?", (layout,))
        return json.loads(rows[0]["mapping"]) if rows else None

    def save_column_mapping(self, layout: str, mapping: dict) -> None:
        with self.transaction() as db:
            db.execute("INSERT INTO column_mappings (layout, mapping) VALUES (?, ?) "
                       "ON CONFLICT (layout) DO UPDATE SET mapping = excluded.mapping", (layout, json.dumps(mapping)))

    # --- accounts ------------------------------------------------------------

    def list_accounts(self) -> list[dict]:
        stats = {row["account_iban"]: row for row in self.query(
            "SELECT account_iban, COUNT(*) AS count, MIN(booking_date) AS first, MAX(booking_date) AS last, "
            "COUNT(balance_cents) AS balances FROM transactions GROUP BY account_iban")}
        empty = {"count": 0, "first": None, "last": None, "balances": 0}
        accounts = []
        for row in self.query("SELECT * FROM accounts ORDER BY kind, name"):
            stat = stats.get(row["key"], empty)
            accounts.append({"key": row["key"], "name": row["name"], "kind": row["kind"], "bank": row["bank"],
                             "transactions": stat["count"], "first_date": stat["first"], "last_date": stat["last"],
                             "has_balance": bool(stat["balances"]), "moved_from": json.loads(row["moved_from"])})
        return accounts

    def update_account(self, key: str, name: str, kind: str) -> dict:
        if not self.query("SELECT 1 FROM accounts WHERE key = ?", (key,)):
            raise NotFound(MessageCode.ACCOUNT_NOT_FOUND)
        with self.transaction() as db:
            db.execute("UPDATE accounts SET name = ?, kind = ? WHERE key = ?", (name.strip(), kind, key))
        self.apply_rules()
        return next(account for account in self.list_accounts() if account["key"] == key)

    # --- transactions --------------------------------------------------------

    def list_transactions(self) -> list[dict]:
        tags: dict[int, list[str]] = {}
        for row in self.query("SELECT transaction_id, tag FROM transaction_tags ORDER BY tag"):
            tags.setdefault(row["transaction_id"], []).append(row["tag"])
        splits: dict[int, list[dict]] = {}
        for row in self.query("SELECT transaction_id, category_id, amount_cents FROM transaction_splits "
                              "ORDER BY transaction_id, position"):
            splits.setdefault(row["transaction_id"], []).append(
                {"category_id": row["category_id"], "amount_cents": row["amount_cents"]})
        rows = self.query("SELECT * FROM transactions ORDER BY booking_date DESC, id DESC")
        return [{**dict(row), "category_manual": bool(row["category_manual"]), "tags": tags.get(row["id"], []),
                 "splits": splits.get(row["id"], [])} for row in rows]

    def stored_transactions(self) -> list[StoredTransaction]:
        names = [name for name in StoredTransaction.__dataclass_fields__]
        rows = self.query(f"SELECT {', '.join(names)} FROM transactions")
        return [StoredTransaction(**dict(row)) for row in rows]

    def update_transactions(self, ids: list[int], *, category_id: int | None = None, set_category: bool = False,
                            add_tags: list[str] | None = None, remove_tags: list[str] | None = None,
                            note: str | None = None, skipped: list[int] | None = None) -> int:
        """Edit the bookings `ids`; returns how many distinct ones still exist. A category change leaves a
        split booking's parts alone and, when `skipped` is given, appends that booking's id to it."""
        if set_category and category_id is not None:
            self.get_category(category_id)
        with self.transaction() as db:
            # Bound as ONE json parameter: a "?" per id hit SQLite's 32,766-variable limit well below
            # the 100,000 ids the API accepts.
            # Only bookings that still exist count: the selection may be stale (an import deleted
            # meanwhile) or hold an id twice, and the caller reports how many were really edited.
            found = [item for (item,) in db.execute(
                "SELECT id FROM transactions WHERE id IN (SELECT value FROM json_each(?)) ORDER BY id",
                (json.dumps(ids),))]
            if not found:
                raise NotFound(MessageCode.BOOKINGS_NOT_FOUND)
            members = json.dumps(found)
            selected = "id IN (SELECT value FROM json_each(?))"
            if set_category:
                # One category for a whole selection would erase the parts the owner allocated by hand, so
                # a split booking is left as it is and counted.
                split = [item for (item,) in db.execute(
                    "SELECT DISTINCT transaction_id FROM transaction_splits WHERE transaction_id IN "
                    "(SELECT value FROM json_each(?)) ORDER BY transaction_id", (members,))]
                if skipped is not None:
                    skipped.extend(split)
                # Clearing a category hands the booking back to the rules; setting one pins it.
                db.execute(f"UPDATE transactions SET category_id = ?, category_manual = ? WHERE {selected} "
                           "AND id NOT IN (SELECT transaction_id FROM transaction_splits)",
                           (category_id, int(category_id is not None), members))
            if note is not None:
                db.execute(f"UPDATE transactions SET note = ? WHERE {selected}", (note.strip(), members))
            for tag in clean_tags(add_tags or []):
                db.executemany("INSERT INTO transaction_tags (transaction_id, tag, manual) VALUES (?, ?, 1) "
                               "ON CONFLICT DO UPDATE SET manual = 1", [(item, tag) for item in found])
            for tag in clean_tags(remove_tags or []):
                db.execute("DELETE FROM transaction_tags WHERE tag = ? AND transaction_id IN "
                           "(SELECT value FROM json_each(?))", (tag, members))
        if set_category and category_id is None:
            self.apply_rules()
        return len(found)

    # --- split bookings --------------------------------------------------------
    # The parts only decide which categories a booking's money counts under. The booking itself stays one
    # row: balances, recurring detection and import identity read its whole amount once, and the rules
    # keep deriving its own category, which no report reads while it is split.

    def set_split(self, transaction_id: int, parts: list[tuple[int, int]]) -> None:
        """Allocate the booking to `parts`, two or more (category id, signed cents in the booking's own
        currency), replacing any split it had in one write. Refused, the earlier split untouched, unless
        the parts add up exactly to the booking's amount."""
        if len(parts) < 2:
            raise ValueError("A split needs at least two parts; remove_split gives the booking one category again.")
        with self.transaction() as db:
            booking = db.execute("SELECT amount_cents, currency FROM transactions WHERE id = ?",
                                 (transaction_id,)).fetchone()
            if not booking:
                raise NotFound(MessageCode.BOOKINGS_NOT_FOUND)
            for category_id in sorted({category_id for category_id, _ in parts}):
                if not db.execute("SELECT 1 FROM categories WHERE id = ?", (category_id,)).fetchone():
                    raise NotFound(MessageCode.CATEGORY_NOT_FOUND, category_id=category_id)
            total = sum(amount for _, amount in parts)
            if total != booking["amount_cents"]:
                raise Unprocessable(MessageCode.SPLIT_SUM_MISMATCH, parts=cents_text(total),
                                    amount=cents_text(booking["amount_cents"]), currency=booking["currency"])
            db.execute("DELETE FROM transaction_splits WHERE transaction_id = ?", (transaction_id,))
            db.executemany("INSERT INTO transaction_splits (transaction_id, position, category_id, amount_cents) "
                           "VALUES (?, ?, ?, ?)", [(transaction_id, position, category_id, amount)
                                                   for position, (category_id, amount) in enumerate(parts)])

    def remove_split(self, transaction_id: int) -> None:
        """Count the booking under its own category again; one that is not split stays as it is."""
        with self.transaction() as db:
            if not db.execute("SELECT 1 FROM transactions WHERE id = ?", (transaction_id,)).fetchone():
                raise NotFound(MessageCode.BOOKINGS_NOT_FOUND)
            db.execute("DELETE FROM transaction_splits WHERE transaction_id = ?", (transaction_id,))

    # --- categories ----------------------------------------------------------

    def list_categories(self) -> list[dict]:
        return [category_record(row) for row in self.query(f"{CATEGORY_QUERY} ORDER BY grp, name")]

    def get_category(self, category_id: int) -> dict:
        rows = self.query(f"{CATEGORY_QUERY} WHERE id = ?", (category_id,))
        if not rows:
            raise NotFound(MessageCode.CATEGORY_NOT_FOUND, category_id=category_id)
        return category_record(rows[0])

    def save_category(self, values: dict, category_id: int | None = None) -> dict:
        record = (values["name"].strip(), values["group"].strip() or "Other", values["color"], int(values["excluded"]))
        try:
            with self.transaction() as db:
                if category_id is None:
                    category_id = db.execute("INSERT INTO categories (name, grp, color, excluded) VALUES (?, ?, ?, ?)",
                                             record).lastrowid
                else:
                    current = self.get_category(category_id)
                    # The keys name starter TEXT: once the owner changes the text, it is theirs.
                    # The UI sends the whole record on every edit, so only a real change clears one.
                    seed_key = current["seed_key"] if record[0] == current["name"] else None
                    group_key = current["group_key"] if record[1] == current["group"] else None
                    db.execute("UPDATE categories SET name = ?, grp = ?, color = ?, excluded = ?, seed_key = ?, "
                               "group_key = ? WHERE id = ?", (*record, seed_key, group_key, category_id))
        except sqlite3.IntegrityError:
            raise Conflict(MessageCode.CATEGORY_NAME_TAKEN, name=record[0]) from None
        return self.get_category(category_id)

    def delete_category(self, category_id: int):
        self.get_category(category_id)
        with self.transaction() as db:
            db.execute("UPDATE transactions SET category_manual = 0 WHERE category_id = ?", (category_id,))
            db.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        self.apply_rules()

    # --- monthly spending targets ----------------------------------------------

    def list_targets(self) -> list[dict]:
        return [dict(row) for row in self.query(
            "SELECT category_id, month, amount_cents FROM spending_targets ORDER BY month, category_id")]

    def set_target(self, category_id: int, month: str, amount_cents: int) -> dict:
        """Set or replace the category's target for `month`; NotFound for a category that is gone."""
        with self.transaction() as db:
            # Checked inside the write, so a category deleted in between cannot leave a target behind.
            if not db.execute("SELECT 1 FROM categories WHERE id = ?", (category_id,)).fetchone():
                raise NotFound(MessageCode.CATEGORY_NOT_FOUND, category_id=category_id)
            db.execute("INSERT INTO spending_targets (category_id, month, amount_cents) VALUES (?, ?, ?) "
                       "ON CONFLICT (category_id, month) DO UPDATE SET amount_cents = excluded.amount_cents",
                       (category_id, month, amount_cents))
        return {"category_id": category_id, "month": month, "amount_cents": amount_cents}

    def delete_target(self, category_id: int, month: str) -> None:
        """Remove the target; removing one that is not set changes nothing."""
        with self.transaction() as db:
            db.execute("DELETE FROM spending_targets WHERE category_id = ? AND month = ?", (category_id, month))

    # --- rules ---------------------------------------------------------------

    def list_rules(self) -> list[dict]:
        return [rule_record(row) for row in self.query("SELECT * FROM rules ORDER BY position, id")]

    def rules(self) -> list[Rule]:
        return [Rule(id=row["id"], pattern=row["pattern"], field=row["field"], match_type=row["match_type"],
                     direction=row["direction"], category_id=row["category_id"], tags=tuple(row["tags"]),
                     enabled=row["enabled"]) for row in self.list_rules()]

    def get_rule(self, rule_id: int) -> dict:
        rows = self.query("SELECT * FROM rules WHERE id = ?", (rule_id,))
        if not rows:
            raise NotFound(MessageCode.RULE_NOT_FOUND, rule_id=rule_id)
        return rule_record(rows[0])

    def save_rule(self, values: dict, rule_id: int | None = None) -> dict:
        if values.get("category_id") is not None:
            self.get_category(values["category_id"])
        record = (values["pattern"].strip(), values["field"], values["match_type"], values["direction"],
                  values.get("category_id"), json.dumps(clean_tags(values.get("tags", []))), int(values["enabled"]))
        with self.transaction() as db:
            if rule_id is None:
                # New rules go first: a rule written for a specific payee should beat the broad starter rules.
                position = (db.execute("SELECT MIN(position) FROM rules").fetchone()[0] or 0) - 1
                rule_id = db.execute(
                    "INSERT INTO rules (pattern, field, match_type, direction, category_id, tags, enabled, position) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (*record, position)).lastrowid
            else:
                self.get_rule(rule_id)
                db.execute("UPDATE rules SET pattern = ?, field = ?, match_type = ?, direction = ?, category_id = ?, "
                           "tags = ?, enabled = ? WHERE id = ?", (*record, rule_id))
        self.apply_rules()
        return self.get_rule(rule_id)

    def delete_rule(self, rule_id: int):
        self.get_rule(rule_id)
        with self.transaction() as db:
            db.execute("DELETE FROM rules WHERE id = ?", (rule_id,))
        self.apply_rules()

    def apply_rules(self) -> int:
        """Re-derive every non-manual category and rule tag. Returns how many bookings changed category."""
        # One hold of the lock from read to write: FastAPI runs routes on a thread pool, and a
        # category set by hand between the two would be overwritten by what was read before it.
        with self._lock:
            return self._derive_rules()

    def _derive_rules(self) -> int:
        own_accounts = {row[0] for row in self.query("SELECT DISTINCT account_iban FROM transactions") if row[0]}
        # By role, not name: the owner may rename either category; a deleted one assigns nothing.
        roles = {row["role"]: row["id"] for row in self.query("SELECT id, role FROM categories WHERE role IS NOT NULL")}
        internal_id = roles.get(defaults.INTERNAL_TRANSFER_ROLE)
        settlement_id = roles.get(defaults.CARD_SETTLEMENT_ROLE, internal_id)
        rows = self.query("SELECT id, category_id, category_manual, counterparty, purpose, counterparty_iban, "
                          "booking_text, amount_cents, currency, account_iban, booking_date FROM transactions")
        kinds = {row["key"]: row["kind"] for row in self.query("SELECT key, kind FROM accounts")}
        movements = [SimpleNamespace(**dict(row)) for row in rows]
        # Built with every booking, so a regex rule too slow for them is skipped whole (rules.RuleSet).
        rule_set = RuleSet(self.rules(), movements)
        settled = {member for pair in transfers.find_pairs(movements, kinds)
                   for member in (pair.outgoing, pair.incoming)}
        category_updates: list[tuple[int | None, int]] = []
        tag_inserts: list[tuple[int, str]] = []
        for row, movement in zip(rows, movements):
            outcome = rule_set.evaluate(movement)
            category = outcome.category_id
            if internal_id is not None and row["counterparty_iban"] in own_accounts:
                category = internal_id
            if settlement_id is not None and row["id"] in settled:
                category = settlement_id
            tag_inserts.extend((row["id"], tag) for tag in outcome.tags)
            if not row["category_manual"] and row["category_id"] != category:
                category_updates.append((category, row["id"]))
        with self.transaction() as db:
            db.executemany("UPDATE transactions SET category_id = ? WHERE id = ?", category_updates)
            db.execute("DELETE FROM transaction_tags WHERE manual = 0")
            db.executemany("INSERT OR IGNORE INTO transaction_tags (transaction_id, tag, manual) VALUES (?, ?, 0)",
                           tag_inserts)
        return len(category_updates)

    # --- tags ----------------------------------------------------------------

    def list_tags(self) -> list[dict]:
        return [{"name": row[0], "count": row[1]} for row in
                self.query("SELECT tag, COUNT(*) FROM transaction_tags GROUP BY tag ORDER BY tag COLLATE NOCASE")]

    def rename_tag(self, old: str, new: str):
        cleaned = clean_tags([new])
        if not cleaned:
            raise Conflict(MessageCode.TAG_EMPTY)
        new = cleaned[0]
        with self.transaction() as db:
            # A booking holding both tags keeps a manual claim from either: if the rule's copy won,
            # deleting that rule would later take the merged tag away from the owner's own assignment.
            db.execute("INSERT INTO transaction_tags (transaction_id, tag, manual) "
                       "SELECT transaction_id, ?, manual FROM transaction_tags WHERE tag = ? "
                       "ON CONFLICT DO UPDATE SET manual = MAX(manual, excluded.manual)", (new, old))
            db.execute("DELETE FROM transaction_tags WHERE tag = ? AND tag != ?", (old, new))
            changed = self._retag_rules(db, lambda tags: [new if tag == old else tag for tag in tags])
        if changed:
            self.apply_rules()

    def delete_tag(self, tag: str):
        with self.transaction() as db:
            db.execute("DELETE FROM transaction_tags WHERE tag = ?", (tag,))
            changed = self._retag_rules(db, lambda tags: [item for item in tags if item != tag])
        if changed:
            self.apply_rules()

    def _retag_rules(self, db: sqlite3.Connection, retag) -> bool:
        """Rewrite every rule's tags with `retag` in the caller's transaction. One rule pass follows for
        all of them; saving each rule on its own re-derived every booking once per rule."""
        changed = False
        for rule in self.list_rules():
            tags = clean_tags(retag(rule["tags"]))
            if tags != rule["tags"]:
                db.execute("UPDATE rules SET tags = ? WHERE id = ?", (json.dumps(tags), rule["id"]))
                changed = True
        return changed

    # --- recurring overrides and housekeeping --------------------------------

    def recurring_statuses(self) -> dict[str, recurring.SavedStatus]:
        """Each saved status with the ids its bookings have now; a deleted booking drops out."""
        statuses: dict[str, tuple[str, set[int]]] = {}
        for row in self.query("SELECT recurring_status.key, status, transactions.id FROM recurring_status "
                              "LEFT JOIN json_each(recurring_status.fingerprints) AS booked "
                              "LEFT JOIN transactions ON transactions.fingerprint = booked.value"):
            _, booked = statuses.setdefault(row["key"], (row["status"], set()))
            if row["id"] is not None:
                booked.add(row["id"])
        return {key: (status, frozenset(booked)) for key, (status, booked) in statuses.items()}

    def set_recurring_status(self, key: str, status: str, transaction_ids: list[int]):
        """Save the owner's status for the series `key` with its bookings; "auto" drops it."""
        ids = frozenset(transaction_ids)
        with self.transaction() as db:
            # The series may still carry a status saved under an older key (recurring.status_of); it
            # goes too, so "auto" really hands the series back to detection and one status follows it.
            # Only within this series' own scope: another account's status shares these bookings.
            scope = recurring.scope_of(key)
            stale = [(saved,) for saved, (_, booked) in self.recurring_statuses().items()
                     if saved == key or (recurring.scope_of(saved) == scope and booked & ids)]
            db.executemany("DELETE FROM recurring_status WHERE key = ?", stale)
            if status != "auto":
                db.execute("INSERT INTO recurring_status (key, status, fingerprints) VALUES (?, ?, ?)",
                           (key, status, json.dumps(self._fingerprints_of(db, ids))))

    @staticmethod
    def _fingerprints_of(db: sqlite3.Connection, ids) -> list[str]:
        return [fingerprint for (fingerprint,) in db.execute(
            "SELECT fingerprint FROM transactions WHERE id IN (SELECT value FROM json_each(?)) ORDER BY fingerprint",
            (json.dumps(sorted(ids)),))]

    def counts(self) -> dict:
        row = self.query("SELECT COUNT(*), MIN(booking_date), MAX(booking_date) FROM transactions")[0]
        return {"transactions": row[0], "first_date": row[1], "last_date": row[2]}

    def reset(self):
        with self.transaction() as db:
            for table in ("transaction_splits", "transaction_tags", "transactions", "imports", "rules", "spending_targets", "categories",
                          "recurring_status", "accounts", "column_mappings"):
                db.execute(f"DELETE FROM {table}")
            # The id names the file, not its content: the views saved for it stay, as they did when they
            # were keyed by the file's path. Every other meta flag restarts with the starter set.
            db.execute("DELETE FROM meta WHERE key != 'database_id'")
        self._seed()
        self._migrate()


def remove_database(path: Path) -> None:
    """Delete a database file with the journal files SQLite may keep beside it."""
    for name in (path.name, f"{path.name}-journal", f"{path.name}-wal", f"{path.name}-shm"):
        try:
            (path.parent / name).unlink(missing_ok=True)
        except OSError as error:
            logging.getLogger(__name__).warning("Could not delete %s: %s", path.parent / name, error)


# How far migrate_currency_identity counts occurrences when it looks for a booking's legacy hash: an
# export that lists one booking more often than this on one day has never been seen.
LEGACY_OCCURRENCES = 1000


def migrate_currency_identity(db: sqlite3.Connection, hashed_as_stored: bool = False) -> None:
    """Move every booking stored under csv_import.legacy_fingerprint to the identity its file gives it
    now: each one not in EUR, and a EUR one numbered after an identical booking in another currency.
    The currency counts as the parser reads it now: until it normalised currency cells (9940ae2) it
    stored the cell as written, so a '€', 'eur' or 'usd' booking is hashed, and its column rewritten,
    as EUR or USD; a cell the parser cannot read keeps its text. The row keeps its id, so its note,
    tags and category stay; a saved recurring status follows the new hash. A booking that matches no
    known hash is left as it is.

    `hashed_as_stored`: the first version of this step already ran. It hashed each booking with its
    currency as written and numbered every spelling apart, so the bookings are found by that hash.
    Spellings of one currency that met in one group are numbered together again, in that order and
    then by row id; the order between them is gone, and either way each stays one booking."""
    spelled = {raw: normalise_currency(raw) or raw
               for (raw,) in db.execute("SELECT DISTINCT currency FROM transactions")}
    foreign = db.execute("SELECT account_iban, booking_date, amount_cents FROM transactions WHERE currency != ?",
                         (STORED_CURRENCY,)).fetchall()
    # Only bookings that share the legacy identity apart from the occurrence can renumber each other.
    groups: dict[str, list[SimpleNamespace]] = {}
    for key in {tuple(row) for row in foreign}:
        for row in db.execute("SELECT * FROM transactions WHERE account_iban = ? AND booking_date = ? "
                              "AND amount_cents = ?", key):
            booking = SimpleNamespace(**dict(row))
            groups.setdefault(legacy_fingerprint(booking, 0), []).append(booking)
    moves: dict[int, tuple[str, str]] = {}
    for members in groups.values():
        numbered = [(occurrence, booking) for booking in members
                    if (occurrence := stored_occurrence(booking, hashed_as_stored)) is not None]
        for occurrence, booking in renumbered(numbered, spelled, hashed_as_stored):
            moved = fingerprint(SimpleNamespace(**{**vars(booking), "currency": spelled[booking.currency]}), occurrence)
            if moved != booking.fingerprint:
                moves[booking.id] = (booking.fingerprint, moved)
    # Two steps, because a EUR booking may take the hash a USD one is leaving.
    db.executemany("UPDATE transactions SET fingerprint = ? WHERE id = ?", [(f"moving:{id_}", id_) for id_ in moves])
    db.executemany("UPDATE transactions SET fingerprint = ? WHERE id = ?",
                   [(moved, id_) for id_, (_, moved) in moves.items()])
    db.executemany("UPDATE transactions SET currency = ? WHERE currency = ?",
                   [(code, raw) for raw, code in spelled.items() if code != raw])
    rename_in_statuses(db, dict(moves.values()))


def renumbered(numbered: list[tuple[int, SimpleNamespace]], spelled: dict[str, str],
               hashed_as_stored: bool) -> list[tuple[int, SimpleNamespace]]:
    """Each booking of one legacy group with the occurrence the parser now counts for it: per currency,
    as read today. `numbered` holds the occurrence each stored hash was made with."""
    if not hashed_as_stored:
        # The legacy count ran over every currency; the new one skips the others' earlier bookings.
        return [(occurrence - sum(earlier < occurrence and spelled[other.currency] != spelled[booking.currency]
                                  for earlier, other in numbered), booking) for occurrence, booking in numbered]
    result = []
    for code in {spelled[booking.currency] for _, booking in numbered}:
        same = sorted(((occurrence, booking.id), booking) for occurrence, booking in numbered
                      if spelled[booking.currency] == code)
        if len({booking.currency for _, booking in same}) == 1:
            # One spelling: the first version counted these exactly as the parser does now.
            result += [(occurrence, booking) for (occurrence, _), booking in same]
        else:
            result += [(index, booking) for index, (_, booking) in enumerate(same)]
    return result


@dataclass(frozen=True)
class StoredMatch:
    """The stored booking an imported row is. `moves` when it is stored under the identity an earlier
    parser gave the row (csv_import.earlier_fingerprints); importing the row moves it to the new one."""
    id: int
    fingerprint: str
    moves: bool


def match_rows(db: sqlite3.Connection, rows: list[ParsedRow], accounts: list[AccountInfo]) -> list[StoredMatch | None]:
    """Per row, the stored booking it is, or None for a new one. A row is found by its own identity,
    else by the one it had under an earlier account key, as long as no other row is that booking.

    The account that kept the earlier key (a statement's first card) is the exception where the
    earlier parser wrote its table: that parser numbered every card's identical purchases together, so
    the row's own identity may name another card's booking. There the earlier identity comes first."""
    earlier = earlier_fingerprints(rows, accounts)
    wanted = list({*(row.fingerprint for row in rows), *(item for item in earlier if item)})
    stored: dict[str, int] = {}
    # SQLite caps bound parameters; 500 per batch stays far below every build's limit.
    for start in range(0, len(wanted), 500):
        batch = wanted[start:start + 500]
        stored.update((found, id_) for id_, found in db.execute(
            f"SELECT id, fingerprint FROM transactions WHERE fingerprint IN ({','.join('?' * len(batch))})", batch))
    renumbered = written_before(rows, accounts, earlier, stored)
    claimed = {stored[row.fingerprint] for row in rows
               if row.fingerprint in stored and row.account_iban not in renumbered}
    matches: list[StoredMatch | None] = []
    for row, old in zip(rows, earlier):
        if row.account_iban not in renumbered and row.fingerprint in stored:
            matches.append(StoredMatch(stored[row.fingerprint], row.fingerprint, False))
            continue
        candidates = (old, row.fingerprint) if row.account_iban in renumbered else (old,)
        found = next((item for item in candidates if item in stored and stored[item] not in claimed), None)
        if found:
            claimed.add(stored[found])
        matches.append(StoredMatch(stored[found], found, found != row.fingerprint) if found else None)
    return settled(matches, rows, stored)


def written_before(rows: list[ParsedRow], accounts: list[AccountInfo], earlier: list[str | None],
                   stored: dict[str, int]) -> set[str]:
    """The earlier account keys whose table the earlier parser wrote: more of the table's rows are
    stored under their earlier identity than under their own. Once the table moved, the own ones win,
    so a statement imported after the upgrade keeps its bookings where they are."""
    tables = {account.key: account.earlier_key for account in accounts if account.earlier_key}
    tables.update({key: key for key in tables.values()})
    votes: dict[str, int] = {}
    for row, old in zip(rows, earlier):
        if row.account_iban in tables:
            table = tables[row.account_iban]
            votes[table] = votes.get(table, 0) + (old in stored) - (row.fingerprint in stored)
    return {table for table, vote in votes.items() if vote > 0}


def settled(matches: list[StoredMatch | None], rows: list[ParsedRow],
            stored: dict[str, int]) -> list[StoredMatch | None]:
    """`matches` without a move onto a hash that a booking no row moves away keeps. That booking stays
    where it is, so the row stays the booking it found, unmoved, rather than fail the whole import.
    Only a store an earlier import left half moved (a card's own export beside the joint one) has one."""
    while True:
        moving = {match.id for match in matches if match and match.moves}
        kept = {found for found, id_ in stored.items() if id_ not in moving}
        blocked = [index for index, (match, row) in enumerate(zip(matches, rows))
                   if match and match.moves and row.fingerprint in kept]
        if not blocked:
            return matches
        for index in blocked:
            matches[index] = replace(matches[index], moves=False)


class CarriedAccount(NamedTuple):
    """The name and kind an account a reimport creates takes over from the account it replaces."""
    name: str
    kind: str


def moved_out(db: sqlite3.Connection, moves: list[tuple[StoredMatch, ParsedRow]]) -> dict[str, list[tuple[ParsedRow, str]]]:
    """Per account key a stored booking leaves, each row that takes one of its bookings away, with the
    account name the booking was stored with. A move that keeps the booking's account is no move here."""
    stored = {id_: (key, name) for id_, key, name in db.execute(
        "SELECT id, account_iban, account_name FROM transactions WHERE id IN (SELECT value FROM json_each(?))",
        (json.dumps([match.id for match, _ in moves]),))}
    leaving: dict[str, list[tuple[ParsedRow, str]]] = {}
    for match, row in moves:
        key, name = stored[match.id]
        if key != row.account_iban:
            leaving.setdefault(key, []).append((row, name))
    return leaving


def carried_accounts(db: sqlite3.Connection, matches: list[StoredMatch | None], rows: list[ParsedRow],
                     accounts: list[AccountInfo]) -> dict[str, CarriedAccount]:
    """Per account key this import creates, what it takes over from an account it replaces. Read before
    the import moves anything, so the preview (main.preview_import) shows the name the import stores.

    Replaced, not split: every booking of the old account moves out of it, all into this one key, and
    no row of this import stays there. The new account then takes the old one's kind, and its name when
    the owner renamed it: a name that is none of the names the import gave its bookings. Split, each
    new account keeps the name its export gives it, so two accounts never share one: a Barclaycard
    statement's second card leaves the first card's account behind, and a C24 export splits its old
    combined account into pockets with their own names. An account that exists already keeps its own."""
    leaving = moved_out(db, [(match, row) for match, row in zip(matches, rows) if match and match.moves])
    moving = {id(row) for items in leaving.values() for row, _ in items}
    # A booking that stays, or a new one: the old account keeps bookings after this import.
    staying = {row.account_iban for row in rows if id(row) not in moving}
    existing = {key for (key,) in db.execute("SELECT key FROM accounts")}
    parsed = {account.key: account for account in accounts}
    carried: dict[str, CarriedAccount] = {}
    for old, items in leaving.items():
        new_keys = {row.account_iban for row, _ in items}
        before = db.execute("SELECT name, kind, (SELECT COUNT(*) FROM transactions WHERE account_iban = accounts.key) "
                            "AS bookings FROM accounts WHERE key = ?", (old,)).fetchone()
        if before is None or len(new_keys) > 1 or before["bookings"] > len(items) or old in staying:
            continue
        new = new_keys.pop()
        if new in existing or new not in parsed:
            continue
        renamed = before["name"] not in {name for _, name in items}
        carried[new] = CarriedAccount(before["name"] if renamed else parsed[new].name, before["kind"])
    return carried


def move_bookings(db: sqlite3.Connection, moves: list[tuple[StoredMatch, ParsedRow]],
                  accounts: list[AccountInfo] = (), carried: dict[str, CarriedAccount] | None = None) -> None:
    """Give each matched stored booking the identity and account of its row. The booking keeps its id,
    so its note, tags and category stay. Two steps, because one card's booking may take the hash
    another card's booking is leaving (match_rows). `carried` is carried_accounts, read before."""
    leaving = moved_out(db, moves)
    db.executemany("UPDATE transactions SET fingerprint = ? WHERE id = ?", [(f"moving:{match.id}", match.id)
                                                                            for match, _ in moves])
    db.executemany("UPDATE transactions SET fingerprint = ?, account_iban = ?, account_name = ? WHERE id = ?",
                   [(row.fingerprint, row.account_iban, row.account_name, match.id) for match, row in moves])
    rename_in_statuses(db, {match.fingerprint: row.fingerprint for match, row in moves})
    targets = {old: {row.account_iban for row, _ in items} for old, items in leaving.items()}
    follow_moved_accounts(db, targets, carried or {}, {account.key: account for account in accounts})


def follow_moved_accounts(db: sqlite3.Connection, targets: dict[str, set[str]], carried: dict[str, CarriedAccount],
                          parsed: dict[str, AccountInfo]) -> None:
    """What the owner chose for an account whose bookings moved to other keys (`targets`: old key -> new
    keys) goes with them. Each new account notes the old key in `moved_from`, so a saved view of it opens
    the new one (frontend lib/savedViews). The statuses saved in the old account's recurring view are
    copied to each new account's view, and leave the old view once no booking is left there. A new
    account takes the name and kind `carried` (carried_accounts) gives it, else its export's own."""
    for old, new_keys in targets.items():
        before = db.execute("SELECT moved_from FROM accounts WHERE key = ?", (old,)).fetchone()
        earlier = {old, *json.loads(before["moved_from"])} if before else {old}
        for new in sorted(new_keys):
            account = parsed.get(new)
            if account:
                name, kind = carried.get(new, (account.name, account.kind))
                db.execute("INSERT OR IGNORE INTO accounts (key, name, kind, bank) VALUES (?, ?, ?, ?)",
                           (new, name, kind, account.bank))
            found = db.execute("SELECT moved_from FROM accounts WHERE key = ?", (new,)).fetchone()
            if found:
                db.execute("UPDATE accounts SET moved_from = ? WHERE key = ?",
                           (json.dumps(sorted({*json.loads(found["moved_from"]), *earlier} - {new})), new))
        emptied = not db.execute("SELECT 1 FROM transactions WHERE account_iban = ? LIMIT 1", (old,)).fetchone()
        move_statuses(db, old, new_keys, emptied)


def move_statuses(db: sqlite3.Connection, old: str, new_keys: set[str], emptied: bool) -> None:
    """Copy the recurring statuses saved in account `old`'s view to each of `new_keys`' views; a status
    already saved there wins. With `emptied`, the old view's statuses go: no booking is left to show."""
    for key, status, booked in db.execute("SELECT key, status, fingerprints FROM recurring_status").fetchall():
        if recurring.scope_of(key) != old:
            continue
        series = key[len(old):]  # "|" and the series' own key
        db.executemany("INSERT OR IGNORE INTO recurring_status (key, status, fingerprints) VALUES (?, ?, ?)",
                       [(f"{new}{series}", status, booked) for new in sorted(new_keys)])
        if emptied:
            db.execute("DELETE FROM recurring_status WHERE key = ?", (key,))


def rename_in_statuses(db: sqlite3.Connection, renamed: dict[str, str]) -> None:
    """Point saved recurring statuses at the bookings' new hashes, so each status keeps its bookings."""
    if not renamed:
        return
    for key, saved in db.execute("SELECT key, fingerprints FROM recurring_status").fetchall():
        booked = json.loads(saved)
        if any(item in renamed for item in booked):
            db.execute("UPDATE recurring_status SET fingerprints = ? WHERE key = ?",
                       (json.dumps(sorted(renamed.get(item, item) for item in booked)), key))


def stored_occurrence(booking: SimpleNamespace, hashed_as_stored: bool) -> int | None:
    """The occurrence index the stored hash was made with: the legacy hash, or with `hashed_as_stored`
    the one that includes the currency as written; None for a hash of another kind."""
    hashed = fingerprint if hashed_as_stored else legacy_fingerprint
    return next((occurrence for occurrence in range(LEGACY_OCCURRENCES)
                 if hashed(booking, occurrence) == booking.fingerprint), None)


def cents_text(cents: int) -> str:
    """Cents as the decimal amount a message quotes, "-89.99"."""
    return f"{'-' if cents < 0 else ''}{abs(cents) // 100}.{abs(cents) % 100:02d}"


def table_columns(db: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}


def category_record(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "name": row["name"], "group": row["grp"], "color": row["color"],
            "excluded": bool(row["excluded"]), "transaction_count": row["transaction_count"],
            "seed_key": row["seed_key"], "group_key": row["group_key"]}


def rule_record(row: sqlite3.Row) -> dict:
    return {**dict(row), "tags": json.loads(row["tags"]), "enabled": bool(row["enabled"])}


def clean_tags(tags: list[str]) -> list[str]:
    cleaned: list[str] = []
    for tag in tags:
        value = " ".join(tag.split())[:40]
        if value and value not in cleaned:
            cleaned.append(value)
    return cleaned
