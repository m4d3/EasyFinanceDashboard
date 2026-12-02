"""Build a demo database for screenshots and presentations: python -m scripts.demo_database <folder>.

It imports three invented accounts through the real parser, so the demo shows what an owner sees:
a giro account (the synthetic Atruvia export), a Visa card whose monthly bill pairs with the giro
debit, and a PayPal wallet whose bank top-ups pair with the giro's PayPal debits. Every name, IBAN
and amount is invented and the output is the same on every run. `--csv-dir` also writes the three
CSV files, for demonstrating the import preview.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date, timedelta
import io
from pathlib import Path
import random

from backend.app.csv_import import parse_csv
from backend.app.paths import DATABASE_NAME
from backend.app.store import Store
from backend.tests.sample_export import ACCOUNT, HEADER, PAYPAL, bookings, money

START, END = date(2025, 1, 1), date(2026, 11, 30)
CARD_NUMBER = "4930 •••• •••• 1234"
CARD_SHOPS = [("Zalando SE", 2990, 12900), ("IKEA Deutschland", 1500, 18000), ("Decathlon", 1200, 8900),
              ("Shell Tankstelle", 4500, 8500), ("Thalia Buecher", 900, 4500), ("MediaMarkt", 2500, 29900),
              ("Booking.com", 8900, 42000), ("Lufthansa", 12900, 38900), ("Restaurant Hafenblick", 3500, 11000)]
PAYPAL_SHOPS = ["eBay Kleinanzeigen", "Etsy", "Steam", "Humble Bundle", "Vinted"]
# Summer holidays on the card get a tag, so the Transactions page shows tags in use.
HOLIDAY = (date(2026, 7, 4), date(2026, 7, 25), "Urlaub Ostsee")
# Rules an owner adds for payees the starter rules do not know; Erika's are left uncategorised.
OWNER_RULES = [("funkfunk", "Phone & internet", ["Vertrag"]), ("fitwerk", "Leisure & travel", ["Vertrag"]),
               ("lufthansa", "Leisure & travel", []), ("ostseehotel", "Leisure & travel", []),
               ("strandkorb", "Leisure & travel", []), ("thalia", "Shopping", []), ("decathlon", "Shopping", []),
               ("mediamarkt", "Shopping", []), ("ebay", "Shopping", []), ("etsy", "Shopping", []),
               ("vinted", "Shopping", []), ("steam", "Leisure & travel", ["Games"]),
               ("humble bundle", "Leisure & travel", ["Games"])]


def card_bookings(rng: random.Random):
    """Yield (day, description, cents) for the card; each month's bill is settled on the 2nd."""
    month = START
    while month <= END:
        next_month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
        days = (next_month - month).days
        spent = []
        spent.append((month.replace(day=5), "Disney Plus", -999))
        for _ in range(rng.randint(3, 7)):
            name, low, high = rng.choice(CARD_SHOPS)
            spent.append((month + timedelta(days=rng.randrange(days)), name.upper(), -rng.randint(low, high)))
        if month.year == HOLIDAY[0].year and month.month == HOLIDAY[0].month:
            for offset, name in ((0, "OSTSEEHOTEL KUEHLUNGSBORN"), (3, "FISCHRESTAURANT AM HAFEN"),
                                 (9, "STRANDKORBVERMIETUNG"), (16, "OSTSEEHOTEL KUEHLUNGSBORN")):
                spent.append((HOLIDAY[0] + timedelta(days=offset), name, -rng.randint(4500, 38000)))
        spent = [item for item in spent if item[0] <= END]
        yield from sorted(spent)
        bill = next_month + timedelta(days=1)
        if bill <= END:
            yield bill, f"Ausgleich Kreditkarte gem. Abrechnung v. {next_month - timedelta(days=1):%d.%m.%y}", \
                -sum(cents for _, _, cents in spent)
        month = next_month


def giro_csv(card: list[tuple[date, str, int]]) -> bytes:
    """The synthetic Atruvia export with the card bills added as giro debits, balance kept running."""
    rows = list(bookings(START, END))
    rows += [(day, "Kreditkartenservice", "DE88120300001020304050", "Lastschrift",
              f"Kreditkartenabrechnung {CARD_NUMBER}", -cents, "", "")
             for day, text, cents in card if text.startswith("Ausgleich")]
    rows.sort(key=lambda row: row[0])
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(HEADER)
    balance = 850000
    for day, name, iban, text, purpose, cents, creditor, mandate in rows:
        balance += cents
        writer.writerow([*ACCOUNT, f"{day:%d.%m.%Y}", f"{day:%d.%m.%Y}", name, iban, "", text, purpose,
                         money(cents), "EUR", money(balance), "", "", creditor, mandate])
    return buffer.getvalue().encode("utf-8")


def card_csv(card: list[tuple[date, str, int]]) -> bytes:
    """DKB's current Visa layout: card number in the preamble, signed amounts with a euro sign."""
    lines = [f'"Karte";"Visa Kreditkarte {CARD_NUMBER}"', '""',
             '"Belegdatum";"Wertstellung";"Status";"Beschreibung";"Umsatztyp";"Betrag";"Fremdwährungsbetrag"']
    for day, text, cents in reversed(card):
        kind = "Lastschrift" if cents > 0 else "Im Geschäft"
        lines.append(f'"{day:%d.%m.%y}";"{day:%d.%m.%y}";"Gebucht";"{text}";"{kind}";"{money(cents)} €";""')
    return ("\r\n".join(lines) + "\r\n").encode("utf-8-sig")


PAYPAL_COLUMNS = ["Datum", "Uhrzeit", "Zeitzone", "Name", "Typ", "Status", "Währung", "Brutto", "Gebühr", "Netto",
                  "Transaktionscode", "Zugehöriger Transaktionscode", "Guthaben", "Auswirkung auf Guthaben"]


def paypal_csv(rng: random.Random) -> bytes:
    """PayPal's activity report: each giro PayPal debit is a merchant payment funded by the bank."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=",", quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow(PAYPAL_COLUMNS)
    for number, (day, name, _, _, purpose, cents, _, _) in enumerate(bookings(START, END)):
        if name != PAYPAL[0]:
            continue
        shop = "Spotify AB" if "Spotify" in purpose else rng.choice(PAYPAL_SHOPS)
        code = f"PP{number:06d}"
        for row_name, kind, amount, own, related, effect in (
                (shop, "Allgemeine Zahlung", cents, code, "", "Soll"),
                ("", "Bankgutschrift auf PayPal-Konto", -cents, f"{code}B", code, "Haben")):
            writer.writerow([f"{day:%d.%m.%Y}", "10:00:00", "Europe/Berlin", row_name, kind, "Abgeschlossen", "EUR",
                             money(amount), "0,00", money(amount), own, related, "0,00", effect])
    return buffer.getvalue().encode("utf-8-sig")


def build(folder: Path, csv_dir: Path | None = None) -> Path:
    path = folder / DATABASE_NAME
    if path.exists():
        raise SystemExit(f"{path} already exists. Choose an empty folder; this script never overwrites a database.")
    rng = random.Random(11)
    card = list(card_bookings(rng))
    files = {"Umsaetze_Girokonto_demo.csv": giro_csv(card), "Visa_Kreditkarte_demo.csv": card_csv(card),
             "PayPal_Aktivitaet_demo.csv": paypal_csv(rng)}
    folder.mkdir(parents=True, exist_ok=True)
    store = Store(path)
    try:
        for file_name, content in files.items():
            result = parse_csv(content, file_name)
            if result.skipped:
                raise SystemExit(f"{file_name}: the parser skipped lines: {result.skipped[:3]}")
            store.add_import(file_name, result.format, result.rows, result.accounts)
        names = {"checking": "Girokonto", "credit_card": "Visa Kreditkarte", "wallet": "PayPal"}
        for account in store.list_accounts():
            store.update_account(account["key"], names[account["kind"]], account["kind"])
        categories = {category["name"]: category["id"] for category in store.list_categories()}
        for pattern, category, tags in OWNER_RULES:
            store.save_rule({"pattern": pattern, "field": "counterparty", "match_type": "contains", "direction": "out",
                             "category_id": categories[category], "tags": tags, "enabled": True})
        store.apply_rules()
        start, end, tag = HOLIDAY
        holiday = [row["id"] for row in store.list_transactions()
                   if start.isoformat() <= row["booking_date"] <= end.isoformat() and row["account_iban"].startswith("card:")]
        store.update_transactions(holiday, add_tags=[tag])
    finally:
        store.close()
    if csv_dir:
        csv_dir.mkdir(parents=True, exist_ok=True)
        for file_name, content in files.items():
            (csv_dir / file_name).write_bytes(content)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, help="empty folder for the demo database")
    parser.add_argument("--csv-dir", type=Path, help="also write the demo CSV files here")
    args = parser.parse_args()
    path = build(args.folder, args.csv_dir)
    print(f"Wrote {path}. Start the app on it with FINANCE_DASHBOARD_DATA={args.folder}.")


if __name__ == "__main__":
    main()
