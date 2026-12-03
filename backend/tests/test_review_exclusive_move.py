"""Two app instances moving their databases into one empty folder: exactly one wins, and the loser
neither overwrites nor deletes the winner's file.

Review finding 2 (2026-12-03): the destination was checked for a database, then copied into in a
separate step, and each instance holds only its own store lock. Two separate Store objects stand in
for two app instances: the second one moves while the first holds the destination, from inside the
first one's `keep` step, so the order is fixed and no timing is involved."""
from contextlib import closing
from datetime import date
import sqlite3

import pytest

from backend.app.csv_import import parse_csv
from backend.app.paths import DATABASE_NAME
from backend.app.store import Conflict, Store
from backend.tests.sample_export import export


def marked_store(folder, marker: str) -> Store:
    store = Store(folder / DATABASE_NAME)
    with store.transaction() as db:
        db.execute("INSERT INTO meta (key, value) VALUES ('marker', ?)", (marker,))
    return store


def marker_in(database) -> str:
    with closing(sqlite3.connect(database)) as db:
        return db.execute("SELECT value FROM meta WHERE key = 'marker'").fetchone()[0]


def imports(store: Store) -> bool:
    parsed = parse_csv(export(end=date(2024, 2, 29)), "Umsaetze.csv")
    return store.add_import("Umsaetze.csv", parsed.format, parsed.rows, parsed.accounts)["rows_new"] > 0


@pytest.fixture
def movers(tmp_path):
    first, second = marked_store(tmp_path / "first", "first"), marked_store(tmp_path / "second", "second")
    destination = tmp_path / "chosen" / DATABASE_NAME
    destination.parent.mkdir()
    yield first, second, destination
    first.close()
    second.close()


def assert_first_won(first: Store, second: Store, destination, tmp_path) -> None:
    assert first.path == destination
    assert second.path == tmp_path / "second" / DATABASE_NAME
    assert marker_in(destination) == "first"
    assert marker_in(second.path) == "second"
    assert not (tmp_path / "first" / DATABASE_NAME).exists()
    # Both keep working on their own file, as a restart would find them.
    assert imports(first) and imports(second)
    assert marker_in(destination) == "first" and marker_in(second.path) == "second"


def test_two_movers_into_one_folder_leave_exactly_one_winner(movers, tmp_path):
    first, second, destination = movers
    lost = []

    def second_moves_meanwhile():
        with pytest.raises(Conflict) as refused:
            second.move_to(destination, lambda: None)
        lost.append(refused.value)

    first.move_to(destination, second_moves_meanwhile)
    assert len(lost) == 1 and "already holds a database" in str(lost[0])
    assert_first_won(first, second, destination, tmp_path)


def test_a_failing_mover_never_deletes_the_winners_file(movers, tmp_path):
    first, second, destination = movers

    def unsaved():
        raise PermissionError("location file is read-only")

    def second_fails_meanwhile():
        with pytest.raises((Conflict, PermissionError)):
            second.move_to(destination, unsaved)

    first.move_to(destination, second_fails_meanwhile)
    assert_first_won(first, second, destination, tmp_path)


def test_a_failure_after_taking_the_destination_frees_it_again(movers, tmp_path):
    first, second, destination = movers

    def unsaved():
        raise PermissionError("location file is read-only")

    with pytest.raises(PermissionError):
        second.move_to(destination, unsaved)
    assert second.path == tmp_path / "second" / DATABASE_NAME
    assert not destination.exists()
    first.move_to(destination, lambda: None)
    assert_first_won(first, second, destination, tmp_path)
