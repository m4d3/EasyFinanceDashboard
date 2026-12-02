"""The store keeps its derived facts right when the owner renames, deletes and re-imports."""
from contextlib import closing
from datetime import date
import json
import sqlite3

from backend.app import recurring
from backend.app.csv_import import AccountInfo, ParsedRow, parse_csv
from backend.app.store import Store
from backend.tests.sample_export import export

GIRO, SAVINGS, CARD = "DE02120300000000202051", "DE89370400440532013000", "card:dkb-visa:1234"
ACCOUNTS = [AccountInfo(GIRO, "Giro", "checking", "Test"), AccountInfo(SAVINGS, "Savings", "savings", "Test"),
            AccountInfo(CARD, "Visa", "credit_card", "Test")]


def row(account, day, cents, counterparty="", purpose="", counterparty_iban="", fingerprint=None):
    return ParsedRow(account_iban=account, account_name="", booking_date=day, value_date=day,
                     counterparty=counterparty, counterparty_iban=counterparty_iban, counterparty_bic="",
                     booking_text="", purpose=purpose, amount_cents=cents, currency="EUR", balance_cents=None,
                     bank_note="", creditor_id="", mandate_ref="",
                     fingerprint=fingerprint or f"{account}|{day}|{cents}|{counterparty}|{purpose}")


TRANSFERS = [row(GIRO, "2025-03-01", -20000, "Me", "Sparen", counterparty_iban=SAVINGS),
             row(SAVINGS, "2025-03-01", 20000, "Me", "Sparen", counterparty_iban=GIRO),
             row(GIRO, "2025-03-02", -45612, "DKB AG", "Kreditkartenabrechnung"),
             row(CARD, "2025-03-04", 45612, "", "Ausgleich Kreditkarte")]


def category_of(store: Store, cents: int) -> str | None:
    names = {category["id"]: category["name"] for category in store.list_categories()}
    return next(names.get(item["category_id"]) for item in store.list_transactions() if item["amount_cents"] == cents)


def rename(store: Store, old: str, new: str):
    category = next(item for item in store.list_categories() if item["name"] == old)
    store.save_category({**category, "name": new}, category["id"])


def test_renamed_built_in_categories_keep_transfers_out_of_the_totals(tmp_path):
    store = Store(tmp_path / "finance.sqlite3")
    store.add_import("all.csv", "Test", TRANSFERS, ACCOUNTS)
    rename(store, "Internal transfer", "Umbuchung")
    rename(store, "Card settlement", "Kartenausgleich")
    store.apply_rules()
    assert category_of(store, -20000) == "Umbuchung"
    assert (category_of(store, -45612), category_of(store, 45612)) == ("Kartenausgleich", "Kartenausgleich")
    store.close()


def test_a_category_named_like_a_deleted_built_in_one_stays_ordinary(tmp_path):
    store = Store(tmp_path / "finance.sqlite3")
    store.add_import("all.csv", "Test", TRANSFERS, ACCOUNTS)
    store.delete_category(next(item["id"] for item in store.list_categories() if item["name"] == "Internal transfer"))
    store.save_category({"name": "Internal transfer", "group": "Transfers", "color": "#8a8f98", "excluded": True})
    store.apply_rules()
    assert category_of(store, -20000) is None
    store.close()


def test_a_database_from_before_roles_finds_its_built_in_categories_after_a_rename(tmp_path):
    path = tmp_path / "finance.sqlite3"
    Store(path).close()
    # The earlier schema: no role column, no index on it, no record of the upgrade.
    with sqlite3.connect(path) as db:
        db.executescript("DROP INDEX categories_role; ALTER TABLE categories DROP COLUMN role; "
                         "DELETE FROM meta WHERE key = 'category_roles';")
    db.close()
    store = Store(path)
    store.add_import("all.csv", "Test", TRANSFERS, ACCOUNTS)
    rename(store, "Internal transfer", "Umbuchung")
    rename(store, "Card settlement", "Kartenausgleich")
    store.apply_rules()
    assert category_of(store, -20000) == "Umbuchung"
    assert category_of(store, 45612) == "Kartenausgleich"
    store.close()


def monthly(counterparty: str, cents: int) -> list[ParsedRow]:
    return [row(GIRO, f"2025-{month:02d}-05", cents, counterparty, "Abo") for month in range(1, 7)]


def statuses(store: Store) -> dict[str, str]:
    """Every detected series' name with the status the recurring page shows for it."""
    saved = store.recurring_statuses()
    return {series.name: recurring.status_of(series, saved) for series in recurring.detect(store.stored_transactions())}


def test_an_ignored_series_does_not_pass_its_status_to_bookings_that_reuse_its_ids(tmp_path):
    store = Store(tmp_path / "finance.sqlite3")
    store.add_import("base.csv", "Test", monthly("Hausverwaltung", -90000), ACCOUNTS)
    store.add_import("gym.csv", "Test", monthly("Alpha Fitness", -2990), ACCOUNTS)
    gym = next(series for series in recurring.detect(store.stored_transactions()) if series.name == "Alpha Fitness")
    store.set_recurring_status(gym.key, "ignored", gym.transaction_ids)
    store.delete_import(next(item["id"] for item in store.list_imports() if item["file_name"] == "gym.csv"))
    store.add_import("stream.csv", "Test", monthly("Beta Streaming", -1299), ACCOUNTS)
    stream = next(series for series in recurring.detect(store.stored_transactions()) if series.name == "Beta Streaming")
    assert stream.transaction_ids == gym.transaction_ids  # SQLite reused the deleted bookings' ids
    assert statuses(store) == {"Hausverwaltung": "auto", "Beta Streaming": "auto"}
    # The status still belongs to the gym's bookings: importing them again brings it back.
    store.add_import("gym.csv", "Test", monthly("Alpha Fitness", -2990), ACCOUNTS)
    assert statuses(store)["Alpha Fitness"] == "ignored"
    store.close()


def test_statuses_saved_by_booking_id_keep_their_series_through_the_upgrade(tmp_path):
    path = tmp_path / "finance.sqlite3"
    store = Store(path)
    parsed = parse_csv(export(end=date(2024, 12, 31)))
    store.add_import("export.csv", parsed.format, parsed.rows, parsed.accounts)
    found = {series.name: series for series in recurring.detect(store.stored_transactions())}
    rent, netflix = found["Hausverwaltung Sonnenhof"], found["Netflix International B.V."]
    before = statuses(store)
    store.close()
    # The earlier schema: a status holds its bookings' ids. Netflix's is saved under a key no series
    # has today, so only its ids can lead it back to its series.
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("DROP TABLE recurring_status; CREATE TABLE recurring_status (key TEXT PRIMARY KEY, "
                         "status TEXT NOT NULL, transaction_ids TEXT NOT NULL DEFAULT '[]'); "
                         "INSERT INTO meta (key, value) VALUES ('recurring_ids', '1');")
        db.executemany("INSERT INTO recurring_status VALUES (?, ?, ?)",
                       [(rent.key, "ignored", json.dumps(rent.transaction_ids)),
                        ("n:netflix international b v:out:bimonthly", "confirmed", json.dumps(netflix.transaction_ids))])
    migrated = Store(path)
    expected = {**before, rent.name: "ignored", netflix.name: "confirmed"}
    assert statuses(migrated) == expected
    assert {key: booked for key, (_, booked) in migrated.recurring_statuses().items()} == {
        rent.key: frozenset(rent.transaction_ids),
        "n:netflix international b v:out:bimonthly": frozenset(netflix.transaction_ids)}
    migrated.close()
    with closing(sqlite3.connect(path)) as db:
        assert "transaction_ids" not in {column[1] for column in db.execute("PRAGMA table_info(recurring_status)")}
