"""Shared builders of the bulk-edit regression tests (limit, distinct count, tag merge)."""
from backend.app.csv_import import AccountInfo, ParsedRow
from backend.app.store import Store

ACCOUNT = "DE02120300000000202051"
# Past SQLite's 32,766 bound-variable limit (measured: Connection.getlimit on the installed 3.50.4).
BEYOND_LIMIT = 33_000
HOSTS = ("testserver",)


def booking(number: int, counterparty: str = "Shop") -> ParsedRow:
    day = f"2025-01-{1 + number % 28:02d}"
    return ParsedRow(account_iban=ACCOUNT, account_name="", booking_date=day, value_date=day,
                     counterparty=counterparty, counterparty_iban="", counterparty_bic="", booking_text="",
                     purpose=f"order {number}", amount_cents=-100 - number, currency="EUR", balance_cents=None,
                     bank_note="", creditor_id="", mandate_ref="", fingerprint=f"bulk|{number}")


def filled(path, count: int, counterparty: str = "Shop") -> Store:
    store = Store(path / "finance.sqlite3")
    store.add_import("all.csv", "Test", [booking(number, counterparty) for number in range(count)],
                     [AccountInfo(ACCOUNT, "Giro", "checking", "Test")])
    return store


def state(store: Store) -> dict[int, tuple]:
    return {item["id"]: (item["category_id"], item["category_manual"], item["note"], tuple(item["tags"]))
            for item in store.list_transactions()}
