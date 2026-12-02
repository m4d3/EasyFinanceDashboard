"""A valid regex that backtracks for minutes is refused on save and skipped in a rule pass, so it never
holds up the app."""
from datetime import date
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from backend.app import rules
from backend.app.csv_import import parse_csv
from backend.app.main import create_app
from backend.app.paths import DATABASE_NAME
from backend.app.rules import Rule, RuleSet
from backend.app.store import Store
from backend.tests.sample_export import export

TEST_HOSTS = ("testserver",)
# Backtracks exponentially in `regex` too: over 0.2 s on the text below, and doubling with each "a".
SLOW = r"(a|aa)+$"
TRAP = "a" * 40 + "!"
# Small budgets keep the suite fast; the code reads them at call time.
RULE_S, PASS_S = 0.1, 0.25
# Room for timer granularity and the fast rules around the slow ones; both budgets overshot by
# under 1 ms in 3 runs (2026-12-02).
SLACK_S = 0.15


@pytest.fixture(autouse=True)
def small_budgets(monkeypatch):
    monkeypatch.setattr(rules, "RULE_BUDGET_S", RULE_S)
    monkeypatch.setattr(rules, "PASS_BUDGET_S", PASS_S)


def booking(purpose: str, cents: int = -1000):
    return SimpleNamespace(counterparty="", purpose=purpose, counterparty_iban="", booking_text="", amount_cents=cents)


def timed(action):
    start = time.perf_counter()
    result = action()
    return result, time.perf_counter() - start


def test_a_slow_rule_is_skipped_for_every_booking_and_the_others_still_apply():
    items = [booking("xaa"), booking("Miete März"), booking(TRAP)]
    rule_set, seconds = timed(lambda: RuleSet([Rule(1, SLOW, match_type="regex", category_id=7),
                                               Rule(2, "miete", category_id=3)], items))
    assert rule_set.skipped == [1]
    # "xaa" matches the slow rule and was searched in time, yet the rule applies to none of them.
    assert [rule_set.evaluate(item).category_id for item in items] == [None, 3, None]
    assert seconds < RULE_S + SLACK_S


def test_slow_rules_together_add_at_most_the_pass_budget():
    many = [Rule(index, SLOW, match_type="regex", category_id=7) for index in range(1, 7)]
    rule_set, seconds = timed(lambda: RuleSet(many, [booking(TRAP)]))
    assert rule_set.skipped == [1, 2, 3, 4, 5, 6]
    # Six rules at their own budget each would take 0.6 s.
    assert seconds < PASS_S + SLACK_S


def test_the_reviewed_pattern_no_longer_blocks():
    """(a+)+$ against "aaa...b" ran for minutes in the standard library's re; `regex` finishes it."""
    found, seconds = timed(lambda: rules.matching(Rule(1, r"(a+)+$", match_type="regex"), [booking("a" * 40 + "b")]))
    assert found == [] and seconds < SLACK_S


def test_a_rule_pass_with_a_slow_rule_stays_quick_and_sorts_the_rest(tmp_path):
    store = Store(tmp_path / "finance.sqlite3")
    parsed = parse_csv(export(end=date(2024, 3, 31)))
    store.add_import("export.csv", parsed.format, parsed.rows, parsed.accounts)
    with store.transaction() as db:
        db.execute("UPDATE transactions SET purpose = ? WHERE counterparty = 'REWE Markt GmbH'", (TRAP,))
        db.execute("INSERT INTO rules (pattern, match_type, category_id, position) VALUES (?, 'regex', NULL, -1)",
                   (SLOW,))
    _, seconds = timed(store.apply_rules)
    names = {category["id"]: category["name"] for category in store.list_categories()}
    rewe = {names.get(row["category_id"]) for row in store.list_transactions() if row["counterparty"] == "REWE Markt GmbH"}
    assert rewe == {"Groceries"}
    assert seconds < PASS_S + 1  # the rest of the pass over about 80 bookings takes well under 1 s
    store.close()


def test_saving_a_slow_regex_is_refused_with_what_to_do(tmp_path):
    store = Store(tmp_path / DATABASE_NAME)
    parsed = parse_csv(export(end=date(2024, 3, 31)))
    store.add_import("export.csv", parsed.format, parsed.rows, parsed.accounts)
    with store.transaction() as db:
        db.execute("UPDATE transactions SET purpose = ? WHERE counterparty = 'REWE Markt GmbH'", (TRAP,))
    store.close()
    with TestClient(create_app(tmp_path, TEST_HOSTS)) as client:
        before = client.get("/api/rules").json()
        refused = client.post("/api/rules", json={"pattern": SLOW, "match_type": "regex"})
        assert refused.status_code == 422
        assert "Simplify it" in refused.json()["detail"]
        assert client.get("/api/rules").json() == before
        rule_id = before[0]["id"]
        assert client.put(f"/api/rules/{rule_id}", json={"pattern": SLOW, "match_type": "regex"}).status_code == 422
        assert client.post("/api/rules", json={"pattern": r"rewe\s", "match_type": "regex"}).status_code == 200
