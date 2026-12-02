"""The store is shared by FastAPI's thread pool: a rule pass must not undo an edit made while it runs."""
import threading

from backend.app.csv_import import parse_csv
from backend.app.rules import RuleSet
from backend.app.store import Store
from backend.tests.sample_export import export

# Long enough for an unguarded edit to finish (a single-row UPDATE takes milliseconds), short
# enough to keep the suite fast; with the lock held the edit stays blocked for all of it.
EDIT_WINDOW_S = 0.5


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
