"""SQLite persistence for imported transactions, categories, rules and tags.

The database lives in the app's own data folder. Imported CSV files are read
once from the uploaded bytes and never referenced again, so the originals stay
untouched. One connection behind a lock: the app has exactly one user, and
FastAPI runs sync routes on a thread pool.
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
import json
import logging
from pathlib import Path
import sqlite3
import threading
from types import SimpleNamespace

from . import defaults, recurring, transfers
from .csv_import import AccountInfo, ParsedRow
from .rules import Rule, RuleSet

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS imports (
  id INTEGER PRIMARY KEY, file_name TEXT NOT NULL, imported_at TEXT NOT NULL, format TEXT NOT NULL,
  rows_total INTEGER NOT NULL, rows_new INTEGER NOT NULL, first_date TEXT, last_date TEXT);
CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, grp TEXT NOT NULL DEFAULT 'Other',
  color TEXT NOT NULL DEFAULT '#8a8f98', excluded INTEGER NOT NULL DEFAULT 0, role TEXT);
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
"""
TRANSACTION_COLUMNS = ("account_iban", "account_name", "booking_date", "value_date", "counterparty",
                       "counterparty_iban", "counterparty_bic", "booking_text", "purpose", "amount_cents",
                       "currency", "balance_cents", "bank_note", "creditor_id", "mandate_ref")
# Categories with how many bookings each holds; callers add WHERE / ORDER BY.
CATEGORY_QUERY = ("SELECT *, (SELECT COUNT(*) FROM transactions WHERE category_id = categories.id) AS transaction_count "
                  "FROM categories")


class NotFound(LookupError):
    pass


class Conflict(ValueError):
    pass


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
    counterparty: str
    counterparty_iban: str
    purpose: str
    booking_text: str
    creditor_id: str
    mandate_ref: str
    category_id: int | None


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

    def use(self, path: Path, keep: Callable[[], None]) -> None:
        """Continue on the database at `path`; `keep` then saves that choice. If either fails, the
        current file stays in use. Every other request waits on the lock until this returns."""
        with self._lock:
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

    def move_to(self, path: Path, keep: Callable[[], None]) -> None:
        """Copy the database to the new file `path`, continue on the copy and delete the old file.
        Until the copy is in use and `keep` has saved the choice, the old file stays untouched."""
        with self._lock:
            old_path = self.path
            try:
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
                remove_database(path)
                raise
            remove_database(old_path)

    @contextmanager
    def transaction(self):
        with self._lock:
            self._db.execute("BEGIN")
            try:
                yield self._db
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    def query(self, sql: str, parameters=()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, parameters).fetchall()

    def _seed(self):
        if self.query("SELECT 1 FROM meta WHERE key = 'seeded'"):
            return
        with self.transaction() as db:
            for name, group, color, excluded in defaults.CATEGORIES:
                db.execute("INSERT OR IGNORE INTO categories (name, grp, color, excluded, role) VALUES (?, ?, ?, ?, ?)",
                           (name, group, color, int(excluded), defaults.ROLES.get(name)))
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
            if "role" not in table_columns(db, "categories"):
                db.execute("ALTER TABLE categories ADD COLUMN role TEXT")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS categories_role ON categories(role)")
            if not db.execute("SELECT 1 FROM meta WHERE key = 'card_settlement'").fetchone():
                name, group, color, excluded = defaults.CARD_SETTLEMENT_CATEGORY
                db.execute("INSERT OR IGNORE INTO categories (name, grp, color, excluded, role) VALUES (?, ?, ?, ?, ?)",
                           (name, group, color, int(excluded), defaults.ROLES[name]))
                db.execute("INSERT INTO meta (key, value) VALUES ('card_settlement', '1')")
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

    # --- imports -----------------------------------------------------------

    def known_fingerprints(self, fingerprints: list[str]) -> set[str]:
        known: set[str] = set()
        # SQLite caps bound parameters; 500 per batch stays far below every build's limit.
        for start in range(0, len(fingerprints), 500):
            batch = fingerprints[start:start + 500]
            marks = ",".join("?" * len(batch))
            known.update(row[0] for row in self.query(
                f"SELECT fingerprint FROM transactions WHERE fingerprint IN ({marks})", batch))
        return known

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
            # Duplicates are found by the insert itself, inside this transaction: a check read before
            # it let two overlapping imports both see a booking as new, and the second one failed.
            columns = ("fingerprint", "import_id", *TRANSACTION_COLUMNS)
            inserted = db.executemany(
                f"INSERT INTO transactions ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))}) "
                "ON CONFLICT (fingerprint) DO NOTHING",
                [(row.fingerprint, import_id, *(getattr(row, name) for name in TRANSACTION_COLUMNS)) for row in rows])
            db.execute("UPDATE imports SET rows_new = ? WHERE id = ?", (inserted.rowcount, import_id))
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
            raise NotFound(f"Import {import_id} does not exist.")
        return dict(rows[0])

    def list_imports(self) -> list[dict]:
        return [dict(row) for row in self.query("SELECT * FROM imports ORDER BY id DESC")]

    def delete_import(self, import_id: int):
        self.get_import(import_id)
        with self.transaction() as db:
            db.execute("DELETE FROM imports WHERE id = ?", (import_id,))
            db.execute("DELETE FROM accounts WHERE key NOT IN (SELECT DISTINCT account_iban FROM transactions)")
        self.apply_rules()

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
                             "has_balance": bool(stat["balances"])})
        return accounts

    def update_account(self, key: str, name: str, kind: str) -> dict:
        if not self.query("SELECT 1 FROM accounts WHERE key = ?", (key,)):
            raise NotFound("This account does not exist any more. Reload the page.")
        with self.transaction() as db:
            db.execute("UPDATE accounts SET name = ?, kind = ? WHERE key = ?", (name.strip(), kind, key))
        self.apply_rules()
        return next(account for account in self.list_accounts() if account["key"] == key)

    # --- transactions --------------------------------------------------------

    def list_transactions(self) -> list[dict]:
        tags: dict[int, list[str]] = {}
        for row in self.query("SELECT transaction_id, tag FROM transaction_tags ORDER BY tag"):
            tags.setdefault(row["transaction_id"], []).append(row["tag"])
        rows = self.query("SELECT * FROM transactions ORDER BY booking_date DESC, id DESC")
        return [{**dict(row), "category_manual": bool(row["category_manual"]), "tags": tags.get(row["id"], [])}
                for row in rows]

    def stored_transactions(self) -> list[StoredTransaction]:
        names = [name for name in StoredTransaction.__dataclass_fields__]
        rows = self.query(f"SELECT {', '.join(names)} FROM transactions")
        return [StoredTransaction(**dict(row)) for row in rows]

    def update_transactions(self, ids: list[int], *, category_id: int | None = None, set_category: bool = False,
                            add_tags: list[str] | None = None, remove_tags: list[str] | None = None,
                            note: str | None = None) -> int:
        if set_category and category_id is not None:
            self.get_category(category_id)
        marks = ",".join("?" * len(ids))
        with self.transaction() as db:
            if set_category:
                # Clearing a category hands the booking back to the rules; setting one pins it.
                db.execute(f"UPDATE transactions SET category_id = ?, category_manual = ? WHERE id IN ({marks})",
                           (category_id, int(category_id is not None), *ids))
            if note is not None:
                db.execute(f"UPDATE transactions SET note = ? WHERE id IN ({marks})", (note.strip(), *ids))
            for tag in clean_tags(add_tags or []):
                db.executemany("INSERT INTO transaction_tags (transaction_id, tag, manual) VALUES (?, ?, 1) "
                               "ON CONFLICT DO UPDATE SET manual = 1", [(item, tag) for item in ids])
            for tag in clean_tags(remove_tags or []):
                db.execute(f"DELETE FROM transaction_tags WHERE tag = ? AND transaction_id IN ({marks})", (tag, *ids))
        if set_category and category_id is None:
            self.apply_rules()
        return len(ids)

    # --- categories ----------------------------------------------------------

    def list_categories(self) -> list[dict]:
        return [category_record(row) for row in self.query(f"{CATEGORY_QUERY} ORDER BY grp, name")]

    def get_category(self, category_id: int) -> dict:
        rows = self.query(f"{CATEGORY_QUERY} WHERE id = ?", (category_id,))
        if not rows:
            raise NotFound(f"Category {category_id} does not exist. Reload the page to see current categories.")
        return category_record(rows[0])

    def save_category(self, values: dict, category_id: int | None = None) -> dict:
        record = (values["name"].strip(), values["group"].strip() or "Other", values["color"], int(values["excluded"]))
        try:
            with self.transaction() as db:
                if category_id is None:
                    category_id = db.execute("INSERT INTO categories (name, grp, color, excluded) VALUES (?, ?, ?, ?)",
                                             record).lastrowid
                else:
                    self.get_category(category_id)
                    db.execute("UPDATE categories SET name = ?, grp = ?, color = ?, excluded = ? WHERE id = ?",
                               (*record, category_id))
        except sqlite3.IntegrityError:
            raise Conflict(f"A category named '{record[0]}' already exists. Choose another name.") from None
        return self.get_category(category_id)

    def delete_category(self, category_id: int):
        self.get_category(category_id)
        with self.transaction() as db:
            db.execute("UPDATE transactions SET category_manual = 0 WHERE category_id = ?", (category_id,))
            db.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        self.apply_rules()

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
            raise NotFound(f"Rule {rule_id} does not exist. Reload the page to see current rules.")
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
            raise Conflict("A tag needs at least one visible character.")
        new = cleaned[0]
        with self.transaction() as db:
            db.execute("INSERT OR IGNORE INTO transaction_tags (transaction_id, tag, manual) "
                       "SELECT transaction_id, ?, manual FROM transaction_tags WHERE tag = ?", (new, old))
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
            stale = [(saved,) for saved, (_, booked) in self.recurring_statuses().items() if saved == key or booked & ids]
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
            for table in ("transaction_tags", "transactions", "imports", "rules", "categories",
                          "recurring_status", "meta", "accounts"):
                db.execute(f"DELETE FROM {table}")
        self._seed()
        self._migrate()


def remove_database(path: Path) -> None:
    """Delete a database file with the journal files SQLite may keep beside it."""
    for name in (path.name, f"{path.name}-journal", f"{path.name}-wal", f"{path.name}-shm"):
        try:
            (path.parent / name).unlink(missing_ok=True)
        except OSError as error:
            logging.getLogger(__name__).warning("Could not delete %s: %s", path.parent / name, error)


def table_columns(db: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}


def category_record(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "name": row["name"], "group": row["grp"], "color": row["color"],
            "excluded": bool(row["excluded"]), "transaction_count": row["transaction_count"]}


def rule_record(row: sqlite3.Row) -> dict:
    return {**dict(row), "tags": json.loads(row["tags"]), "enabled": bool(row["enabled"])}


def clean_tags(tags: list[str]) -> list[str]:
    cleaned: list[str] = []
    for tag in tags:
        value = " ".join(tag.split())[:40]
        if value and value not in cleaned:
            cleaned.append(value)
    return cleaned
