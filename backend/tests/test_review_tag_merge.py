"""Renaming a tag onto another one keeps the owner's manual claim on every booking."""
from backend.app.csv_import import AccountInfo
from backend.app.store import Store
from backend.tests.bulk_helpers import ACCOUNT, booking, filled, state


def add_rule(store: Store, tag: str, counterparty: str) -> int:
    return store.save_rule({"pattern": counterparty, "field": "counterparty", "match_type": "equals",
                            "direction": "any", "tags": [tag], "enabled": True})["id"]


def tags_of(store: Store) -> dict[str, list[str]]:
    return {item["purpose"]: item["tags"] for item in store.list_transactions()}


def test_merging_a_manual_tag_onto_a_rule_tag_keeps_it_when_the_rule_goes(tmp_path):
    store = Store(tmp_path / "finance.sqlite3")
    rows = [booking(1, "Shop"), booking(2, "Shop"), booking(3, "Cafe")]
    store.add_import("all.csv", "Test", rows, [AccountInfo(ACCOUNT, "Giro", "checking", "Test")])
    rule = add_rule(store, "Food", "Shop")
    add_rule(store, "Food", "Cafe")
    by_purpose = {item["purpose"]: item["id"] for item in store.list_transactions()}
    # Booking 1 holds the rule's "Food" and the owner's own "Mine"; booking 3 is a control.
    store.update_transactions([by_purpose["order 1"]], add_tags=["Mine"])
    for _ in range(2):  # repeating the rename leaves the same state
        store.rename_tag("Mine", "Food")
        assert tags_of(store)["order 1"] == ["Food"]
    store.delete_rule(rule)
    after = tags_of(store)
    assert after["order 1"] == ["Food"]
    assert after["order 2"] == []
    assert after["order 3"] == ["Food"]
    store.close()


def test_rules_see_one_merged_tag_per_rename_even_when_nothing_else_holds_it(tmp_path):
    store = filled(tmp_path, 2)
    first = sorted(state(store))[0]
    store.update_transactions([first], add_tags=["Mine"])
    store.rename_tag("Mine", "Other")
    assert state(store)[first][3] == ("Other",)
    store.close()
