"""Detect recurring payments (rent, salary, subscriptions, insurance) from booking history.

Pure logic over plain values. Bookings are grouped by SEPA mandate when the bank
supplies one (creditor ID + mandate reference identify a direct-debit contract
exactly), otherwise by the normalised counterparty name and direction. A group
qualifies when the gaps between its bookings sit on one cadence. Groups that
mix several contracts -- PayPal pays many merchants under one mandate -- are
split into amount clusters first, so a monthly PayPal subscription is still found.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
import re
from statistics import median
from typing import Protocol


class Booking(Protocol):
    id: int
    booking_date: str
    amount_cents: int
    currency: str
    counterparty: str
    counterparty_iban: str
    purpose: str
    creditor_id: str
    mandate_ref: str
    category_id: int | None


@dataclass(frozen=True)
class Cadence:
    name: str
    days: float
    low: int
    high: int
    per_year: float
    min_count: int

    def fits(self, gap: int) -> bool:
        """One period apart, or two when a period was skipped."""
        return self.low <= gap <= self.high or 2 * self.low <= gap <= 2 * self.high


# Gap windows are wide enough for weekends and bank holidays shifting a booking
# (a monthly debit lands 26-35 days after the previous one in observed exports)
# but do not overlap, so a median gap maps to at most one cadence.
CADENCES = (
    Cadence("weekly", 7, 5, 9, 52.18, 4),
    Cadence("biweekly", 14, 12, 16, 26.09, 4),
    Cadence("monthly", 30.44, 26, 35, 12, 3),
    Cadence("bimonthly", 60.88, 55, 66, 6, 3),
    Cadence("quarterly", 91.31, 82, 100, 4, 3),
    Cadence("half-yearly", 182.62, 170, 195, 2, 2),
    Cadence("yearly", 365.25, 350, 380, 1, 2),
)
# Share of gaps that must sit inside the cadence window (a skipped month counts as
# inside when it is exactly two periods). Below 0.75, salary-like irregular
# transfers between friends started to qualify in synthetic tests.
REGULARITY = 0.75
# Bookings within 15 % (or 3 EUR for small amounts) of a cluster's median belong to it;
# wide enough for a utility bill drifting, narrow enough to keep two PayPal
# subscriptions apart.
CLUSTER_RATIO = 0.15
CLUSTER_FLOOR_CENTS = 300
# The currency every amount is assumed to be in unless the export names another (csv_import).
DEFAULT_CURRENCY = "EUR"
LEGAL_SUFFIXES =re.compile(r"\b(gmbh|co|kg|ag|se|ug|mbh|ev|ltd|inc|sarl|bv|sagt danke|europe|deutschland)\b")


@dataclass
class Series:
    key: str
    name: str
    purpose: str
    cadence: str
    interval_days: float
    direction: str
    currency: str
    count: int
    first_date: str
    last_date: str
    next_date: str
    typical_amount_cents: int
    last_amount_cents: int
    yearly_amount_cents: int
    amount_varies: bool
    price_change_pct: float | None
    active: bool
    category_id: int | None
    transaction_ids: list[int] = field(default_factory=list)


def normalise_name(name: str) -> str:
    folded = re.sub(r"[^a-zäöüß ]", " ", name.lower())
    folded = LEGAL_SUFFIXES.sub(" ", folded)
    return " ".join(folded.split()[:4])


def group_key(booking: Booking) -> str:
    """Bookings of one contract: the same payee or mandate, direction and currency. A currency
    never joins another's series (12 USD and 7 EUR are not one price). EUR adds nothing to the
    key, so a status saved before currencies were tracked still names its series."""
    direction = "in" if booking.amount_cents > 0 else "out"
    if booking.currency != DEFAULT_CURRENCY:
        direction += f":{booking.currency}"
    if booking.creditor_id and booking.mandate_ref:
        return f"m:{booking.creditor_id}:{booking.mandate_ref}:{direction}"
    name = normalise_name(booking.counterparty)
    if name:
        return f"n:{name}:{direction}"
    if booking.counterparty_iban:
        return f"i:{booking.counterparty_iban}:{direction}"
    return ""


def classify(gaps: list[int]) -> Cadence | None:
    if not gaps:
        return None
    middle = median(gaps)
    for cadence in CADENCES:
        if cadence.low <= middle <= cadence.high:
            regular = sum(1 for gap in gaps if cadence.fits(gap))
            return cadence if regular / len(gaps) >= REGULARITY else None
    return None


def amount_clusters(bookings: list[Booking]) -> list[list[Booking]]:
    clusters: list[list[Booking]] = []
    for booking in sorted(bookings, key=lambda item: abs(item.amount_cents)):
        if clusters:
            current = clusters[-1]
            centre = median(abs(item.amount_cents) for item in current)
            if abs(abs(booking.amount_cents) - centre) <= max(centre * CLUSTER_RATIO, CLUSTER_FLOOR_CENTS):
                current.append(booking)
                continue
        clusters.append([booking])
    return [sorted(cluster, key=lambda item: (item.booking_date, item.id)) for cluster in clusters]


def as_series(key: str, bookings: list[Booking], cadence: Cadence, latest: date) -> Series:
    amounts = [item.amount_cents for item in bookings]
    recent = amounts[-3:]
    typical = int(median(recent))
    last_date = date.fromisoformat(bookings[-1].booking_date)
    names = Counter(item.counterparty for item in bookings if item.counterparty)
    purposes = Counter(item.purpose for item in bookings if item.purpose)
    categories = Counter(item.category_id for item in bookings if item.category_id is not None)
    spread = max(abs(amount) for amount in amounts) - min(abs(amount) for amount in amounts)
    first_typical = int(median(amounts[:3]))
    change = None
    if first_typical and abs(typical - first_typical) / abs(first_typical) >= 0.03:
        change = round((abs(typical) - abs(first_typical)) / abs(first_typical) * 100, 1)
    return Series(
        key=key,
        name=names.most_common(1)[0][0] if names else "Unknown",
        purpose=purposes.most_common(1)[0][0] if purposes else "",
        cadence=cadence.name,
        interval_days=cadence.days,
        direction="in" if typical > 0 else "out",
        currency=bookings[0].currency,
        count=len(bookings),
        first_date=bookings[0].booking_date,
        last_date=bookings[-1].booking_date,
        next_date=(last_date + timedelta(days=round(cadence.days))).isoformat(),
        typical_amount_cents=typical,
        last_amount_cents=amounts[-1],
        yearly_amount_cents=round(typical * cadence.per_year),
        amount_varies=spread > max(abs(typical) * 0.05, 100),
        price_change_pct=change,
        # One and a half periods plus a week of slack before a series counts as ended.
        active=(latest - last_date).days <= cadence.days * 1.5 + 7,
        category_id=categories.most_common(1)[0][0] if categories else None,
        transaction_ids=[item.id for item in bookings],
    )


def gaps_of(bookings: list[Booking]) -> list[int]:
    dates = [date.fromisoformat(item.booking_date) for item in bookings]
    return [(later - earlier).days for earlier, later in zip(dates, dates[1:])]


def prune(cluster: list[Booking], cadence: Cadence) -> list[Booking]:
    """Drop one-off purchases that happen to cost about the same as the subscription:
    a real instalment has another one exactly one (or, after a skipped period, two)
    periods away; a stray purchase in between has none."""
    days = [date.fromisoformat(item.booking_date).toordinal() for item in cluster]

    def on_schedule(index: int) -> bool:
        return any(cadence.fits(abs(days[index] - other)) for position, other in enumerate(days) if position != index)

    return [booking for index, booking in enumerate(cluster) if on_schedule(index)]


def detect(bookings: list[Booking], scope: str = "") -> list[Series]:
    """The series in `bookings`. A `scope` (the account the bookings were cut down to) is part of
    every key: one merchant paid from two accounts is two series there, each with its own status."""
    if not bookings:
        return []
    prefix = f"{scope}|" if scope else ""
    latest = max(date.fromisoformat(item.booking_date) for item in bookings)
    groups: dict[str, list[Booking]] = defaultdict(list)
    for booking in bookings:
        key = group_key(booking)
        if key and booking.amount_cents:
            groups[key].append(booking)
    found: list[Series] = []
    for key, members in groups.items():
        members.sort(key=lambda item: (item.booking_date, item.id))
        cadence = classify(gaps_of(members))
        if cadence and len(members) >= cadence.min_count:
            found.append(as_series(f"{prefix}{key}:{cadence.name}", prune(members, cadence), cadence, latest))
            continue
        for cluster in amount_clusters(members):
            cadence = classify(gaps_of(cluster))
            if cadence:
                cluster = prune(cluster, cadence)
            # A cluster is cut out of noisier bookings, so two matching amounts half a
            # year apart are chance, not a contract: clusters need three bookings.
            if cadence and len(cluster) >= max(cadence.min_count, 3):
                bucket = round(abs(median(item.amount_cents for item in cluster)) / 100)
                found.append(as_series(f"{prefix}{key}:{cadence.name}:{bucket}", cluster, cadence, latest))
    found.sort(key=lambda series: (not series.active, -abs(series.yearly_amount_cents)))
    return found


# An owner's status for a series ("confirmed" / "ignored") with the bookings it was given for.
SavedStatus = tuple[str, frozenset[int]]


UNSCOPED_KEY = re.compile(r"[mni]:")


def scope_of(key: str) -> str:
    """The account a series key was cut down to by `detect`, "" for the series of all accounts.
    An unscoped key starts with its group kind ("m:", "n:" or "i:", see `group_key`); a scoped one starts
    with the account key, which may itself hold colons (`card:amex:1234`, `wallet:paypal`) but never
    starts with a kind letter, and ends at the first "|". A mandate reference holding a "|" cannot
    fake a scope, because the kind prefix is tested first."""
    if UNSCOPED_KEY.match(key):
        return ""
    scope, bar, _ = key.partition("|")
    return scope if bar else ""


def status_of(series: Series, saved: dict[str, SavedStatus]) -> str:
    """The owner's status for `series`: saved under its key, else under the saved series of the SAME
    scope (one account's view, or all accounts) it shares the most bookings with. The key names the
    cadence and, for an amount cluster, the amount, so a price rise or a new cadence changes it while
    the payments stay the same. Another scope's status never applies: ignoring a merchant in one
    account's view must not hide it in the All-accounts view or in another account's."""
    if series.key in saved:
        return saved[series.key][0]
    ids = set(series.transaction_ids)
    scope = scope_of(series.key)
    status, shared = max(((status, len(ids & booked)) for key, (status, booked) in saved.items() if scope_of(key) == scope),
                         key=lambda item: item[1], default=("auto", 0))
    return status if shared else "auto"
