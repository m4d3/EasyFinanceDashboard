"""Find money that only moved between the owner's own accounts.

Pure logic over plain values. The case that matters most is a credit card: every purchase is on
the card statement, and the same money leaves the checking account once a month as a settlement
debit. Before the card is imported that debit is the only trace of the spending and must count;
once the card's own bookings exist, the debit and the card-side payment are a transfer between two
own accounts and must not count twice. PayPal works the same way as a wallet account.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import re
from typing import Protocol

# Card settlements and wallet top-ups take a few banking days; observed gaps between the checking
# debit and the card-side credit are 0-7 days, so 10 leaves room for weekends and holidays.
MAX_DAYS_APART = 10
# Booking texts that name a card settlement or a wallet top-up on either side.
SETTLEMENT_WORDS = re.compile(
    r"kreditkart|kartenabrechnung|ausgleich|abrechnung karte|"
    r"visa|mastercard|american express|amex|barclaycard|advanzia|hanseatic|genialcard|"
    r"paypal|lastschrift.*einzug|einzahlung|zahlung erhalten|payment received|bankgutschrift|"
    r"umbuchung|übertrag|uebertrag|top.?up|aufladung",
    re.IGNORECASE)
LINKED_KINDS = {"credit_card", "wallet"}


class Movement(Protocol):
    id: int
    account_iban: str
    booking_date: str
    amount_cents: int
    currency: str
    counterparty: str
    purpose: str
    booking_text: str


@dataclass(frozen=True)
class Pair:
    outgoing: int
    incoming: int


def mentions_settlement(item: Movement) -> bool:
    return bool(SETTLEMENT_WORDS.search(f"{item.counterparty} {item.purpose} {item.booking_text}"))


def find_pairs(items: list[Movement], kinds: dict[str, str]) -> list[Pair]:
    """Pair each outflow with the nearest unpaired inflow of the same size and currency on another
    own account.

    A pair needs a card or wallet account on one side and a settlement word on either side:
    two unrelated 50 EUR bookings are not a transfer, and neither are 100 EUR out and 100 USD in.
    """
    if len({item.account_iban for item in items}) < 2:
        return []
    incoming: dict[tuple[int, str], list[Movement]] = {}
    for item in items:
        if item.amount_cents > 0:
            incoming.setdefault((item.amount_cents, item.currency), []).append(item)
    used: set[int] = set()
    pairs: list[Pair] = []
    # A settlement pays INTO the card. A card's own outflow is a purchase, and its text names the
    # card ("VISA REWE ..."), which the settlement words would otherwise take for a settlement.
    outflows = sorted((item for item in items
                       if item.amount_cents < 0 and kinds.get(item.account_iban) != "credit_card"),
                      key=lambda item: (item.booking_date, item.id))
    for out in outflows:
        day = date.fromisoformat(out.booking_date)
        best: Movement | None = None
        best_gap = MAX_DAYS_APART + 1
        for candidate in incoming.get((-out.amount_cents, out.currency), []):
            if candidate.id in used or candidate.account_iban == out.account_iban:
                continue
            gap = abs((date.fromisoformat(candidate.booking_date) - day).days)
            if gap > MAX_DAYS_APART or gap >= best_gap:
                continue
            linked = kinds.get(out.account_iban) in LINKED_KINDS or kinds.get(candidate.account_iban) in LINKED_KINDS
            # A refund on the card that happens to equal some checking payment is not a settlement,
            # so one side must also say so. Checking-to-checking moves are left to the IBAN rule.
            if linked and (mentions_settlement(out) or mentions_settlement(candidate)):
                best, best_gap = candidate, gap
        if best is not None:
            used.add(best.id)
            pairs.append(Pair(outgoing=out.id, incoming=best.id))
    return pairs
