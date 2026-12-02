"""Auto-categorisation rules: pure matching, no storage.

The first enabled rule (by position) that matches decides the category; tags of
every matching rule are collected. Manual choices are never overwritten -- the
store only applies the result to transactions the user has not edited.
"""
from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Iterable, Literal, Protocol

# Not the standard library's re: a valid pattern such as (a|aa)+$ backtracks for minutes on a
# 40-character text, and only `regex` can stop a search part-way (its `timeout`).
import regex

Field = Literal["any", "counterparty", "purpose", "counterparty_iban", "booking_text"]
MatchType = Literal["contains", "equals", "starts_with", "regex"]
Direction = Literal["any", "in", "out"]

# Seconds of searching one regex rule may spend on all bookings, and all regex rules on one rule
# pass together. Ordinary patterns took 0.6-5 us per booking (5 patterns over 10 014 synthetic
# bookings, 2026-12-02), so 0.5 s still covers about 100 000 distinct booking texts; the pass cap
# bounds what slow rules add to a pass -- which holds the store lock -- at about 2 s.
RULE_BUDGET_S = 0.5
PASS_BUDGET_S = 2.0


class Matchable(Protocol):
    counterparty: str
    purpose: str
    counterparty_iban: str
    booking_text: str
    amount_cents: int


@dataclass(frozen=True)
class Rule:
    id: int
    pattern: str
    field: Field = "any"
    match_type: MatchType = "contains"
    direction: Direction = "any"
    category_id: int | None = None
    tags: tuple[str, ...] = ()
    enabled: bool = True


@dataclass(frozen=True)
class RuleOutcome:
    category_id: int | None
    tags: tuple[str, ...]
    rule_id: int | None


def field_text(item: Matchable, field: Field) -> str:
    if field == "any":
        return " ".join([item.counterparty, item.purpose, item.counterparty_iban, item.booking_text])
    return getattr(item, field)


class TooSlow(Exception):
    """A regex rule spent its time budget before it had searched every text it was given."""


class BoundedSearch:
    """text -> bool for one regex, with one time budget across every call; raises TooSlow once it is
    spent. Bookings repeat their texts, so each distinct text is searched once."""

    def __init__(self, expression: regex.Pattern, seconds: float):
        self._expression = expression
        self._found: dict[str, bool] = {}
        self.budget = self.left = seconds

    def __call__(self, text: str) -> bool:
        if text in self._found:
            return self._found[text]
        if self.left <= 0:
            raise TooSlow
        start = time.perf_counter()
        try:
            found = self._expression.search(text, timeout=self.left) is not None
        except TimeoutError:
            raise TooSlow from None
        finally:
            self.left -= time.perf_counter() - start
        self._found[text] = found
        return found


def compile_matcher(rule: Rule, seconds: float | None = None):
    """Return text -> bool. A broken regex matches nothing instead of failing the whole import; a
    working one is a BoundedSearch with `seconds` (default RULE_BUDGET_S) to spend."""
    needle = rule.pattern.strip().lower()
    if not needle:
        return lambda _text: False
    if rule.match_type == "regex":
        try:
            expression = regex.compile(rule.pattern, regex.IGNORECASE)
        except regex.error:
            return lambda _text: False
        return BoundedSearch(expression, RULE_BUDGET_S if seconds is None else seconds)
    if rule.match_type == "equals":
        return lambda text: text.strip().lower() == needle
    if rule.match_type == "starts_with":
        return lambda text: text.strip().lower().startswith(needle)
    return lambda text: needle in text.lower()


def regex_error(pattern: str) -> str | None:
    try:
        regex.compile(pattern)
    except regex.error as error:
        return f"The pattern is not a valid regular expression: {error}."
    return None


def slow_regex_error(pattern: str, field: Field, items: Iterable[Matchable]) -> str | None:
    """Refuse a regex that cannot search `items` within RULE_BUDGET_S: a rule pass would skip it."""
    try:
        matches(Rule(id=0, pattern=pattern, field=field, match_type="regex"), items)
    except TooSlow:
        return (f"This regular expression needs more than {RULE_BUDGET_S:g} s to check your bookings, "
                "so it would hold up the app. Simplify it: avoid a repeat inside a repeat such as (a+)+ "
                "or (a|aa)+, or use 'contains' or 'starts with' instead.")
    return None


def direction_matches(direction: Direction, amount_cents: int) -> bool:
    if direction == "in":
        return amount_cents > 0
    if direction == "out":
        return amount_cents < 0
    return True


def matches(rule: Rule, items: Iterable[Matchable], matcher=None) -> list[Matchable]:
    """The items `rule` matches; raises TooSlow when a regex rule spends its budget first."""
    matcher = matcher or compile_matcher(rule)
    return [item for item in items
            if direction_matches(rule.direction, item.amount_cents) and matcher(field_text(item, rule.field))]


def matching(rule: Rule, items: list[Matchable]) -> list[Matchable]:
    """The items `rule` matches; none for a regex rule too slow to finish, as in a rule pass."""
    try:
        return matches(rule, items)
    except TooSlow:
        return []


class RuleSet:
    def __init__(self, rules: list[Rule], items: Iterable[Matchable] = ()):
        """`items` are the bookings evaluate() will be asked about. Every regex rule searches them all
        up front, within RULE_BUDGET_S and what is left of PASS_BUDGET_S: a rule that cannot finish
        is skipped for every booking and listed in `skipped`, never applied to only the ones it
        reached in time. Later calls answer from what that search found."""
        items = list(items)
        self.skipped: list[int] = []
        self._rules = []
        pass_left = PASS_BUDGET_S
        for rule in rules:
            if not rule.enabled:
                continue
            matcher = compile_matcher(rule, min(RULE_BUDGET_S, pass_left))
            if isinstance(matcher, BoundedSearch):
                try:
                    matches(rule, items, matcher)
                except TooSlow:
                    self.skipped.append(rule.id)
                    continue
                finally:
                    pass_left -= matcher.budget - matcher.left
            self._rules.append((rule, matcher))

    def evaluate(self, item: Matchable) -> RuleOutcome:
        category_id: int | None = None
        rule_id: int | None = None
        tags: list[str] = []
        for rule, matcher in self._rules:
            if not direction_matches(rule.direction, item.amount_cents):
                continue
            try:
                if not matcher(field_text(item, rule.field)):
                    continue
            except TooSlow:  # a booking the set was not built with, after the budget ran out
                continue
            if category_id is None and rule.category_id is not None:
                category_id, rule_id = rule.category_id, rule.id
            tags.extend(tag for tag in rule.tags if tag not in tags)
        return RuleOutcome(category_id=category_id, tags=tuple(tags), rule_id=rule_id)
