"""The demo database behind the README screenshots builds through the real parser and pairs its card bills."""
import pytest

from backend.app.store import Store
from scripts.demo_database import build


def test_demo_database_shows_every_feature(tmp_path):
    path = build(tmp_path / "data", tmp_path / "csv")
    store = Store(path)
    try:
        assert sorted(account["kind"] for account in store.list_accounts()) == ["checking", "credit_card", "wallet"]
        names = {category["id"]: category["name"] for category in store.list_categories()}
        rows = store.list_transactions()
        settled = [row for row in rows if names.get(row["category_id"]) == "Card settlement"]
        # 22 monthly card bills and 56 PayPal top-ups, each paired with its giro debit.
        assert len(settled) == 2 * (22 + 56)
        assert {row["counterparty"] for row in rows if row["category_id"] is None} == {"Erika Mustermann"}
        assert any(row["tags"] for row in rows)
    finally:
        store.close()
    assert sorted(item.name for item in (tmp_path / "csv").iterdir()) == [
        "PayPal_Aktivitaet_demo.csv", "Umsaetze_Girokonto_demo.csv", "Visa_Kreditkarte_demo.csv"]
    with pytest.raises(SystemExit):
        build(tmp_path / "data")
