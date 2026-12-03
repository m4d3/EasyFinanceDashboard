"""Recurring detection and rule matching against the synthetic export."""
from types import SimpleNamespace

from backend.app import recurring
from backend.app.csv_import import parse_csv
from backend.app.rules import Rule, RuleSet, compile_matcher, matching
from backend.tests.sample_export import export


def bookings():
    rows = parse_csv(export()).rows
    return [SimpleNamespace(id=index, category_id=None, **{key: getattr(row, key) for key in (
        "booking_date", "amount_cents", "currency", "counterparty", "counterparty_iban", "creditor_id", "mandate_ref",
        "purpose", "booking_text")}) for index, row in enumerate(rows)]


def by_name(found, fragment, amount=None):
    return [series for series in found if fragment in series.name
            and (amount is None or series.typical_amount_cents == amount)]


def test_fixed_costs_and_income_are_found_with_their_cadence():
    found = recurring.detect(bookings())
    expected = [("Hausverwaltung", -95000, "monthly"), ("Netflix", -1399, "monthly"),
                ("Funkfunk", -2999, "monthly"), ("Muster Versicherung", -8750, "quarterly"),
                ("Muster Versicherung", -42000, "yearly"), ("Nordlicht", 320000, "monthly")]
    for name, amount, cadence in expected:
        matches = by_name(found, name, amount)
        assert [series.cadence for series in matches] == [cadence], name


def test_subscription_paid_through_a_shared_mandate_is_split_out():
    found = recurring.detect(bookings())
    paypal = by_name(found, "PayPal")
    assert [(series.cadence, series.typical_amount_cents) for series in paypal] == [("monthly", -1099)]


def test_price_increase_is_reported():
    power = by_name(recurring.detect(bookings()), "Stadtwerke")[0]
    assert power.typical_amount_cents == -9200
    assert power.price_change_pct == 17.9
    assert power.yearly_amount_cents == -9200 * 12


def test_irregular_shopping_is_not_recurring():
    found = recurring.detect(bookings())
    assert not by_name(found, "REWE")
    assert not by_name(found, "AMAZON")
    assert not by_name(found, "Erika")


def test_series_ends_when_the_payments_stop():
    items = [item for item in bookings() if not (item.counterparty.startswith("Netflix")
                                                 and item.booking_date >= "2025-06-01")]
    netflix = by_name(recurring.detect(items), "Netflix")[0]
    assert not netflix.active
    assert netflix.last_date == "2025-05-03"


def test_a_status_follows_the_series_it_shares_the_most_bookings_with():
    series = SimpleNamespace(key="n:spotify:out:monthly:13", transaction_ids=[4, 5, 6])
    saved = {"n:spotify:out:monthly:10": ("ignored", frozenset({1, 2, 3, 4, 5})),
             "n:spotify:out:monthly:12": ("confirmed", frozenset({6}))}
    assert recurring.status_of(series, saved) == "ignored"
    assert recurring.status_of(series, {**saved, series.key: ("confirmed", frozenset())}) == "confirmed"
    assert recurring.status_of(series, {"n:other:out:monthly": ("ignored", frozenset({9}))}) == "auto"
    assert recurring.status_of(series, {}) == "auto"


def item(counterparty="", purpose="", amount=-100, booking_text="", counterparty_iban=""):
    return SimpleNamespace(counterparty=counterparty, purpose=purpose, amount_cents=amount,
                           booking_text=booking_text, counterparty_iban=counterparty_iban)


def test_first_matching_rule_sets_category_and_all_add_tags():
    rules = RuleSet([Rule(1, "rewe", category_id=10, tags=("food",), direction="out"),
                     Rule(2, "markt", category_id=20, tags=("local",)),
                     Rule(3, "rewe", category_id=30, direction="in")])
    outcome = rules.evaluate(item("REWE Markt GmbH"))
    assert (outcome.category_id, outcome.tags, outcome.rule_id) == (10, ("food", "local"), 1)
    refund = rules.evaluate(item("REWE Markt", amount=500))
    assert (refund.category_id, refund.tags) == (20, ("local",))


def test_match_types_and_a_broken_regex():
    assert compile_matcher(Rule(1, "netflix", match_type="equals"))("Netflix ")
    assert compile_matcher(Rule(1, "net", match_type="starts_with"))("Netflix")
    assert compile_matcher(Rule(1, r"abo\s+\d+", match_type="regex"))("Abo  12")
    assert not compile_matcher(Rule(1, "(", match_type="regex"))("(")
    assert len(matching(Rule(1, "gehalt", field="purpose"), [item(purpose="Gehalt 01"), item("Gehalt")])) == 1
