"""Auto-categorisation rules: pure matching, no storage.

The first enabled rule (by position) that matches decides the category; tags of
every matching rule are collected. Manual choices are never overwritten -- the
store only applies the result to transactions the user has not edited.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal, Protocol

Field = Literal["any", "counterparty", "purpose", "counterparty_iban", "booking_text"]
MatchType = Literal["contains", "equals", "starts_with", "regex"]
Direction = Literal["any", "in", "out"]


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


def compile_matcher(rule: Rule):
    """Return text -> bool. A broken regex matches nothing instead of failing the whole import."""
    needle = rule.pattern.strip().lower()
    if not needle:
        return lambda _text: False
    if rule.match_type == "regex":
        try:
            expression = re.compile(rule.pattern, re.IGNORECASE)
        except re.error:
            return lambda _text: False
        return lambda text: expression.search(text) is not None
    if rule.match_type == "equals":
        return lambda text: text.strip().lower() == needle
    if rule.match_type == "starts_with":
        return lambda text: text.strip().lower().startswith(needle)
    return lambda text: needle in text.lower()


def regex_error(pattern: str) -> str | None:
    try:
        re.compile(pattern)
    except re.error as error:
        return f"The pattern is not a valid regular expression: {error}."
    return None


def direction_matches(direction: Direction, amount_cents: int) -> bool:
    if direction == "in":
        return amount_cents > 0
    if direction == "out":
        return amount_cents < 0
    return True


def matching(rule: Rule, items: list[Matchable]) -> list[Matchable]:
    matcher = compile_matcher(rule)
    return [item for item in items
            if direction_matches(rule.direction, item.amount_cents) and matcher(field_text(item, rule.field))]


class RuleSet:
    def __init__(self, rules: list[Rule]):
        self._rules = [(rule, compile_matcher(rule)) for rule in rules if rule.enabled]

    def evaluate(self, item: Matchable) -> RuleOutcome:
        category_id: int | None = None
        rule_id: int | None = None
        tags: list[str] = []
        for rule, matcher in self._rules:
            if not direction_matches(rule.direction, item.amount_cents):
                continue
            if not matcher(field_text(item, rule.field)):
                continue
            if category_id is None and rule.category_id is not None:
                category_id, rule_id = rule.category_id, rule.id
            tags.extend(tag for tag in rule.tags if tag not in tags)
        return RuleOutcome(category_id=category_id, tags=tuple(tags), rule_id=rule_id)
