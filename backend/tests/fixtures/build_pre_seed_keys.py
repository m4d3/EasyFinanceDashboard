"""Rebuild fixtures/pre_seed_keys.sql: a database as the app wrote it BEFORE categories.seed_key existed.

Run it from a checkout whose backend/app has no seed_key (it was run on 148753b with the message-code
commit on top, neither of which touches the schema), never from a later one: a later Store would add the column itself and the fixture would no
longer be pre-change. The state it leaves, for backend/tests/test_i18n_seed_keys.py:
  Salary            kept as seeded
  Groceries         renamed to "Lebensmittel", group kept ("Daily life")
  Utilities         group changed to "Home", name kept
  Shopping          renamed to "Spending", group kept
  Trips             a user category with a name and a group no seed uses

The migration cannot tell a user category named and grouped exactly like a seed from the seed itself,
so the fixture holds none.

    python backend/tests/fixtures/build_pre_seed_keys.py
"""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from backend.app.store import Store  # noqa: E402

TARGET = Path(__file__).with_name("pre_seed_keys.sql")


def by_name(store: Store) -> dict[str, dict]:
    return {item["name"]: item for item in store.list_categories()}


def main() -> None:
    with TemporaryDirectory() as folder:
        database = Path(folder) / "finance.db"
        store = Store(database)
        assert "seed_key" not in store.get_category(1), "run this on code from before seed_key"
        names = by_name(store)
        groceries, utilities, shopping = names["Groceries"], names["Utilities"], names["Shopping"]
        store.save_category({"name": "Lebensmittel", "group": groceries["group"], "color": groceries["color"],
                             "excluded": False}, groceries["id"])
        store.save_category({"name": "Utilities", "group": "Home", "color": utilities["color"], "excluded": False},
                            utilities["id"])
        store.save_category({"name": "Spending", "group": shopping["group"], "color": shopping["color"],
                             "excluded": False}, shopping["id"])
        store.save_category({"name": "Trips", "group": "Holidays", "color": "#445566", "excluded": False})
        store.close()
        with closing(sqlite3.connect(database)) as db:
            TARGET.write_text("\n".join(db.iterdump()) + "\n", encoding="utf-8")
    print(f"wrote {TARGET}")


if __name__ == "__main__":
    main()
