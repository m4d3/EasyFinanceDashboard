"""Rebuild the pre-upgrade import fixtures: databases as OLDER code wrote them, which the upgrade must read.

Each fixture is a SQL dump (`iterdump`) of a database that an old commit's parser and store wrote while
importing a few CSV files. Nothing here can run on today's code: a current Store would migrate the
database itself and the fixture would no longer be pre-upgrade. So the builder checks the old commit
out of git (`git archive`) into a temp folder and runs the import in a child process that imports
`backend.app` from THAT folder.

    python backend/tests/fixtures/build_import_fixtures.py                    # rewrite every fixture here
    python backend/tests/fixtures/build_import_fixtures.py --out DIR [NAME..] # into DIR, only NAME(s)
    python backend/tests/fixtures/build_import_fixtures.py --list

It needs the repository's own .venv (fastapi, httpx) and the old commits in the local clone. The dump is
written with LF line ends, as git stores it; a Windows working tree shows the file with CRLF, which
`tools/test_fixture_builders.py` (the gate that rebuilds all of them and compares) folds back.

The two kinds, by what a test must start from:
  pre_*  the database the parser and store of the commit wrote by importing the scenario's files and
         then editing a booking (a note and a tag, or a SQL UPDATE, or a confirmed recurring status).
  v1_*   the pre_* database of the same name after it was OPENED by the commit that first migrated the
         currency identity (204ca5f, which hashed a currency cell like '€' as a currency of its own).
         Nothing is imported or edited: the migration is the only thing that touches it.
  pre_seed_keys  built by build_pre_seed_keys.py, which this script copies into the extracted commit and runs there.
The scenario data below is a frozen copy of what each test's docstring describes ("importing STATEMENT
below"), so a later edit of a test cannot change what an old commit wrote.
"""
from __future__ import annotations

import argparse
import base64
from contextlib import closing
from dataclasses import dataclass
import io
from pathlib import Path
import sqlite3
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DATABASE_NAME = "finance.sqlite3"  # backend.app.paths.DATABASE_NAME in every commit used here
HOSTS = ("testserver",)

# The last parser whose import identity ignored the currency and numbered cards one way and the
# layouts another; the commits just before the fix each of two later fixtures belongs to; and the
# first version of the currency identity migration.
LEGACY = "b0c2c26"
BEFORE_MULTI_CARD = "f8e591b"
BEFORE_C24_POCKETS = "50ea47a"
FIRST_CURRENCY_STEP = "204ca5f"
BEFORE_SEED_KEYS = "95188b3"


# ---- the CSV files each scenario imports -----------------------------------------------------------

def _crlf(lines: list[str], encoding: str = "utf-8") -> bytes:
    return ("\r\n".join(lines) + "\r\n").encode(encoding)


def giro(*rows: tuple[str, ...]) -> bytes:
    """A Giro export; each row is (day, payee, purpose, amount, currency cell)."""
    header = "Buchungstag;Empfänger;Verwendungszweck;Betrag;Währung"
    return _crlf([header, *(";".join(row) for row in rows)])


def atruvia(*bookings: tuple[str, str, str, str, str]) -> bytes:
    """A GLS Bank export of one account; each booking is (day, payee, purpose, amount, currency)."""
    header = ("Bezeichnung Auftragskonto;IBAN Auftragskonto;BIC Auftragskonto;Bankname Auftragskonto;Buchungstag;"
              "Valutadatum;Name Zahlungsbeteiligter;IBAN Zahlungsbeteiligter;BIC (SWIFT-Code) Zahlungsbeteiligter;"
              "Buchungstext;Verwendungszweck;Betrag;Waehrung;Saldo nach Buchung;Bemerkung;Kategorie;Steuerrelevant;"
              "Glaeubiger ID;Mandatsreferenz")
    rows = [f"Girokonto;DE11430609671234567800;GENODEM1GLS;GLS Bank;{day};{day};{payee};;;Kartenzahlung;{purpose};"
            f"{amount};{currency};;;;;;" for day, payee, purpose, amount, currency in bookings]
    return _crlf([header, *rows])


def barclaycard(*purchases: tuple[str, str, str, str], preamble: tuple[str, ...] = ()) -> bytes:
    """A Barclaycard sheet saved as CSV; each purchase is (card's last four, day, amount, merchant)."""
    header = ("Referenznummer;Buchungsdatum;Buchungsdatum;Betrag;Beschreibung;Typ;Status;Kartennummer;Originalbetrag;"
              "Mögliche Zahlpläne;Land;Karteninhaber;Kartennetzwerk;Kontaktlose Bezahlung;Details")
    rows = [f"{index};{day};{day};{amount} €;{merchant};Belastung;Berechnet;4321 XXXX XXXX {card};{amount} €;;DE;"
            f"Max Mustermann;Visa;Nein;{merchant}" for index, (card, day, amount, merchant) in enumerate(purchases)]
    return _crlf([*preamble, header, *rows])


def c24(*bookings: tuple) -> bytes:
    """A C24 export; each booking is (type, day, amount, payee, payee IBAN, purpose, (number, name))."""
    header = ("Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,IBAN,BIC,Verwendungszweck,"
              "Beschreibung,Kontonummer,Kontoname,Kategorie,Unterkategorie,Bargeldabhebung")
    rows = [f'{kind},{day},,"{amount} €",{payee},{iban},,{purpose},,{number},{name},,,'
            for kind, day, amount, payee, iban, purpose, (number, name) in bookings]
    return _crlf([header, *rows], "utf-8-sig")


BAKERY_BREAD = ("05.03.2025", "Bakery", "Bread", "-3,50")
PAYEE_IBAN = "DE75512108001245126199"
MAIN, POCKET = ("123456789", "Hauptkonto"), ("987654321", "Sparpocket")
INTEREST = ("Gutschrift", "25.10.2026", "0,42", "C24 Bank", "", "Zinsen", POCKET)
BARCLAY_SINGLE = barclaycard(("5555", "01.02.2025", "-9,99", "STREAMING"), ("5555", "02.02.2025", "-15,00", "BOOKS"))
BARCLAY_TWO_CARDS = barclaycard(
    ("9876", "05.03.2025", "-29,99", "AMAZON EU SARL"), ("1234", "05.03.2025", "-4,50", "BAKERY"),
    ("1234", "05.03.2025", "-4,50", "BAKERY"), ("9876", "06.03.2025", "-12,00", "CINEMA"),
    ("9876", "06.03.2025", "-12,00", "CINEMA"), ("1234", "07.03.2025", "-60,00", "TRAIN"))
C24_EXPORT = c24(
    ("Überweisung", "20.10.2026", "1250,00", "Nordlicht Software GmbH", PAYEE_IBAN, "Gehalt", MAIN),
    ("Online-Kartenzahlung", "22.10.2026", "-23,80", "REWE Markt GmbH", "", "Einkauf", MAIN),
    INTEREST,
    ("Überweisung", "26.10.2026", "500,00", "Nordlicht Software GmbH", PAYEE_IBAN, "Bonus", POCKET))


# ---- scenarios and the fixtures built from them -----------------------------------------------------

@dataclass(frozen=True)
class Scenario:
    """What a pre_* database holds: the files imported in order, then the edits that follow."""
    files: tuple[tuple[str, bytes], ...]
    note: tuple[str, str, str] | None = None  # (counterparty or purpose prefix, note, tag) set over the API
    confirm_recurring: str | None = None      # a series key whose first booking is confirmed afterwards
    sql: tuple[str, ...] = ()                 # UPDATEs run last, on the closed database
    imported_at: str = ""                     # the wall-clock second the committed dump recorded, pinned (below)


# `imports.imported_at` is the only byte that depends on when a fixture was built (measured: the other
# 100+ lines of all nine dumps matched on the first rebuild). Each scenario pins the second its committed
# dump recorded, so a rebuild is byte-identical; no test reads the value.
SCENARIOS = {
    "currency_identity": Scenario(
        files=(("first.csv", atruvia(
            ("03.03.2026", "Shop Inc", "Order 42", "-12,00", "USD"), ("04.03.2026", "Bakery", "Bread", "-3,50", "EUR"),
            ("04.03.2026", "Bakery", "Bread", "-3,50", "EUR"), ("05.03.2026", "Cafe", "Coffee", "-4,00", "USD"),
            ("05.03.2026", "Cafe", "Coffee", "-4,00", "EUR"))),),
        note=("Shop Inc", "receipt kept", "trip"), confirm_recurring="shop-inc",
        imported_at="2026-12-03T12:43:30"),
    "multi_card": Scenario(
        files=(("single.csv", BARCLAY_SINGLE), ("cards.csv", BARCLAY_TWO_CARDS)),
        note=("TRAIN", "second card", "kids"), imported_at="2026-12-03T12:59:13"),
    "c24_pockets": Scenario(files=(("c24.csv", C24_EXPORT),), note=("Zinsen", "pocket interest", "savings"),
                            imported_at="2026-12-03T13:05:01"),
    "currency_text": Scenario(
        files=(("euro.csv", giro(("01.03.2025", "Shop A", "Order 1", "-12,00", "€"),
                                 ("02.03.2025", "Shop B", "Order 2", "-5,00", "€"),
                                 (*BAKERY_BREAD, "€"), (*BAKERY_BREAD, "€"))),
               ("lower.csv", giro(("03.03.2025", "Shop C", "Order 3", "-7,00", "eur"),
                                  ("04.03.2025", "Shop D", "Order 4", "-9,00", "usd"))),
               ("upper.csv", giro((*BAKERY_BREAD, "EUR"), (*BAKERY_BREAD, "EUR"), (*BAKERY_BREAD, "EUR")))),
        sql=("UPDATE transactions SET note = 'receipt kept' WHERE counterparty = 'Shop A'",),
        imported_at="2026-12-03T13:45:18"),
    "currency_word": Scenario(
        files=(("word.csv", giro(("06.03.2025", "Shop E", "Order 5", "-8,00", "Euro"),
                                 ("07.03.2025", "Shop F", "Order 6", "-6,00", "EURO"))),),
        sql=("UPDATE transactions SET note = 'receipt kept' WHERE counterparty = 'Shop E'",),
        imported_at="2026-12-03T13:45:20"),
    "card_order": Scenario(
        files=(("bc.csv", barclaycard(("9876", "01.03.2025", "-1,00", "FIRST"), ("1234", "05.03.2025", "-4,50", "FEE"),
                                      ("9876", "05.03.2025", "-4,50", "FEE"), ("1234", "07.03.2025", "-60,00", "TRAIN"))),),
        sql=("UPDATE transactions SET note = 'card 9876 fee' WHERE id = 3",), imported_at="2026-12-03T13:54:24"),
    "card_preamble": Scenario(
        files=(("bc.csv", barclaycard(("1234", "01.03.2025", "-1,00", "FIRST"), ("9876", "05.03.2025", "-4,50", "FEE"),
                                      preamble=("Hauptkarte;4321 XXXX XXXX 9876", ""))),),
        sql=("UPDATE transactions SET note = 'card 1234 first' WHERE id = 1",), imported_at="2026-12-03T13:45:22"),
}


@dataclass(frozen=True)
class Fixture:
    name: str            # the file stem under fixtures/
    commit: str          # the code that wrote or opened the database
    scenario: str = ""   # key of SCENARIOS
    opens: str | None = None  # a v1_* fixture: the pre_* fixture whose database that commit opens
    script: str | None = None  # a builder of its own in this folder, run inside the extracted commit


FIXTURES = [
    Fixture("pre_currency_identity", LEGACY, "currency_identity"),
    Fixture("pre_multi_card", BEFORE_MULTI_CARD, "multi_card"),
    Fixture("pre_c24_pockets", BEFORE_C24_POCKETS, "c24_pockets"),
    Fixture("pre_currency_text", LEGACY, "currency_text"),
    Fixture("pre_currency_word", LEGACY, "currency_word"),
    Fixture("pre_card_order", LEGACY, "card_order"),
    Fixture("pre_card_preamble", LEGACY, "card_preamble"),
    Fixture("v1_currency_text", FIRST_CURRENCY_STEP, "currency_text", opens="pre_currency_text"),
    Fixture("v1_currency_word", FIRST_CURRENCY_STEP, "currency_word", opens="pre_currency_word"),
    # Written by its own script, which needs a checkout from before categories.seed_key (the commit that
    # gave every error a message code, the last one without it); it is copied into the extracted tree so
    # its ROOT is that tree.
    Fixture("pre_seed_keys", BEFORE_SEED_KEYS, script="build_pre_seed_keys.py"),
]


# ---- the child process: runs against the OLD backend.app -------------------------------------------

def run_scenario(scenario: Scenario, folder: Path, restore: Path | None) -> str:
    """Import the scenario's files with the backend.app on sys.path and return the database's dump.

    With `restore`, that dump is loaded first and only OPENED: the old store's migration runs, nothing
    is imported or edited."""
    from fastapi.testclient import TestClient

    from backend.app import paths
    from backend.app.main import create_app

    paths.location_file = lambda: folder / "location.json"  # never read or write the user's own
    database = folder / DATABASE_NAME
    if restore:
        with closing(sqlite3.connect(database)) as db:
            db.executescript(restore.read_text(encoding="utf-8"))
    target_id = None
    with TestClient(create_app(folder, HOSTS)) as client:
        if restore:
            client.get("/api/transactions")  # the store opens on first use
        else:
            for name, content in scenario.files:
                response = client.post("/api/imports", json={
                    "file_name": name, "content_base64": base64.b64encode(content).decode()})
                assert response.status_code == 200, response.text
            if scenario.note:
                prefix, note, tag = scenario.note
                target = next(item for item in client.get("/api/transactions").json()
                              if item["counterparty"].startswith(prefix) or item["purpose"].startswith(prefix))
                target_id = target["id"]
                client.patch("/api/transactions", json={"ids": [target_id], "note": note, "add_tags": [tag]})
    if scenario.confirm_recurring and not restore:
        from backend.app.store import Store
        store = Store(database)
        store.set_recurring_status(scenario.confirm_recurring, "confirmed", [target_id])
        store.close()
    with closing(sqlite3.connect(database)) as db:
        if not restore:
            with db:
                for statement in scenario.sql:
                    db.execute(statement)
                db.execute("UPDATE imports SET imported_at = ?", (scenario.imported_at,))
        return "\n".join(db.iterdump()) + "\n"


# ---- the parent: extract the old code, run the child -----------------------------------------------

def extract_commit(commit: str, destination: Path) -> None:
    """Write the commit's `backend/` into `destination` (no checkout, no change to this clone)."""
    archive = subprocess.run(["git", "archive", "--format=tar", commit, "backend"], cwd=ROOT, check=True,
                             stdout=subprocess.PIPE).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(destination, filter="data")


def build(fixture: Fixture, built: dict[str, str]) -> str:
    """The dump of one fixture; `built` memoises the dumps of this run, a v1_* fixture opens one of them."""
    if fixture.name in built:
        return built[fixture.name]
    restore_from = None
    with TemporaryDirectory(prefix="fixture-builder-") as temp:
        temp_path = Path(temp)
        extract_commit(fixture.commit, temp_path / "tree")
        (temp_path / "database").mkdir()
        if fixture.script:
            inside = temp_path / "tree" / "backend" / "tests" / "fixtures"
            inside.mkdir(parents=True, exist_ok=True)
            (inside / fixture.script).write_bytes((HERE / fixture.script).read_bytes())
            subprocess.run([sys.executable, str(inside / fixture.script)], check=True, cwd=temp_path / "tree")
            # The script writes with the platform's line ends; the dump itself holds no carriage return.
            dump = (inside / f"{fixture.name}.sql").read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
            built[fixture.name] = dump
            return dump
        if fixture.opens:
            source = next(item for item in FIXTURES if item.name == fixture.opens)
            restore_from = temp_path / "restore.sql"
            restore_from.write_bytes(build(source, built).encode("utf-8"))
        command = [sys.executable, str(Path(__file__).resolve()), "--child", fixture.scenario,
                   str(temp_path / "tree"), str(temp_path / "database"), str(temp_path / "dump.sql")]
        if restore_from:
            command.append(str(restore_from))
        subprocess.run(command, check=True, cwd=temp_path / "tree")
        dump = (temp_path / "dump.sql").read_bytes().decode("utf-8")
    built[fixture.name] = dump
    return dump


def write_fixtures(destination: Path, names: list[str]) -> None:
    chosen = [item for item in FIXTURES if not names or item.name in names]
    unknown = set(names) - {item.name for item in FIXTURES}
    if unknown:
        sys.exit(f"unknown fixture(s) {sorted(unknown)}; --list names them")
    destination.mkdir(parents=True, exist_ok=True)
    built: dict[str, str] = {}
    for fixture in chosen:
        dump = build(fixture, built)
        (destination / f"{fixture.name}.sql").write_bytes(dump.encode("utf-8"))
        print(f"wrote {destination / (fixture.name + '.sql')} ({len(dump.splitlines())} lines, code of {fixture.commit})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*", help="fixtures to rebuild (default: all)")
    parser.add_argument("--out", type=Path, default=HERE, help="folder to write into (default: next to this script)")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--child", nargs="+", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        scenario, tree, folder, dump, *restore = args.child
        sys.path.insert(0, tree)
        text = run_scenario(SCENARIOS[scenario], Path(folder), Path(restore[0]) if restore else None)
        Path(dump).write_bytes(text.encode("utf-8"))
    elif args.list:
        for item in FIXTURES:
            print(f"{item.name:24} code of {item.commit}" + (f", opens {item.opens}" if item.opens else ""))
    else:
        write_fixtures(args.out, args.names)


if __name__ == "__main__":
    main()
