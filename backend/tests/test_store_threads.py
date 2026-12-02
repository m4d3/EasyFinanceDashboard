"""The store is shared by FastAPI's thread pool: a rule pass must not undo an edit made while it runs,
and two imports at once must not trip over each other."""
from contextlib import contextmanager
from datetime import date
import threading

from backend.app.csv_import import parse_csv
from backend.app.rules import RuleSet
from backend.app.store import Store
from backend.tests.sample_export import export

# Long enough for an unguarded edit to finish (a single-row UPDATE takes milliseconds), short
# enough to keep the suite fast; with the lock held the edit stays blocked for all of it.
EDIT_WINDOW_S = 0.5
# Far longer than two threads need to reach the barrier; a timeout fails the test, never hangs it.
BARRIER_TIMEOUT_S = 10


def test_a_category_set_by_hand_during_a_rule_pass_survives_it(tmp_path, monkeypatch):
    store = Store(tmp_path / "finance.sqlite3")
    parsed = parse_csv(export())
    store.add_import("export.csv", parsed.format, parsed.rows, parsed.accounts)
    ids = {category["name"]: category["id"] for category in store.list_categories()}
    rewe = next(row["id"] for row in store.list_transactions() if row["counterparty"] == "REWE Markt GmbH")
    # A rule the next pass will apply: REWE moves from Groceries to Shopping.
    with store.transaction() as db:
        db.execute("INSERT INTO rules (pattern, field, category_id, position) VALUES ('rewe', 'counterparty', ?, -1)",
                   (ids["Shopping"],))

    reading, release = threading.Event(), threading.Event()
    evaluate = RuleSet.evaluate

    def paused(self, item):
        # Hold the pass between its read and its write until the edit has had its chance.
        if not reading.is_set():
            reading.set()
            release.wait()
        return evaluate(self, item)

    monkeypatch.setattr(RuleSet, "evaluate", paused)
    rule_pass = threading.Thread(target=store.apply_rules)
    edit = threading.Thread(target=store.update_transactions, args=([rewe],),
                            kwargs={"category_id": ids["Dining out"], "set_category": True})
    rule_pass.start()
    reading.wait()
    edit.start()
    edit.join(EDIT_WINDOW_S)
    release.set()
    rule_pass.join()
    edit.join()

    row = next(row for row in store.list_transactions() if row["id"] == rewe)
    assert (row["category_id"], row["category_manual"]) == (ids["Dining out"], True)
    store.close()


def test_two_overlapping_imports_at_once_store_each_booking_once(tmp_path, monkeypatch):
    store = Store(tmp_path / "finance.sqlite3")
    parsed = parse_csv(export(end=date(2024, 12, 31)))
    third = len(parsed.rows) // 3
    # The first two thirds and the last two thirds: one third is in both.
    first, second = parsed.rows[:2 * third], parsed.rows[third:]
    distinct = len(parsed.rows)

    # Both imports have read what they need and stand at the door of their first write.
    arrived = threading.Barrier(2, timeout=BARRIER_TIMEOUT_S)
    passed: set[threading.Thread] = set()
    transaction = Store.transaction

    @contextmanager
    def side_by_side(self):
        if threading.current_thread() not in passed and threading.current_thread() is not threading.main_thread():
            passed.add(threading.current_thread())
            arrived.wait()
        with transaction(self) as db:
            yield db

    monkeypatch.setattr(Store, "transaction", side_by_side)
    results, errors = [], []

    def run(rows):
        try:
            results.append(store.add_import("export.csv", parsed.format, rows, parsed.accounts)["rows_new"])
        except Exception as error:  # noqa: BLE001 -- the assertion below names it
            errors.append(error)

    imports = [threading.Thread(target=run, args=(rows,)) for rows in (first, second)]
    for thread in imports:
        thread.start()
    for thread in imports:
        thread.join()

    assert errors == []
    assert sum(results) == distinct
    assert store.counts()["transactions"] == distinct
    store.close()
