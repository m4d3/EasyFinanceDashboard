"""Card settlements and wallet top-ups pair off as transfers; ordinary bookings never do."""
from types import SimpleNamespace

from backend.app.transfers import find_pairs

CHECKING, CARD, PAYPAL, SAVINGS = "DE02120300000000202051", "card:dkb-visa:1234", "wallet:paypal", "DE89370400440532013000"
KINDS = {CHECKING: "checking", CARD: "credit_card", PAYPAL: "wallet", SAVINGS: "savings"}


def booking(id, account, day, cents, counterparty="", purpose="", booking_text="", currency="EUR"):
    return SimpleNamespace(id=id, account_iban=account, booking_date=day, amount_cents=cents, currency=currency,
                           counterparty=counterparty, purpose=purpose, booking_text=booking_text)


def pairs(items):
    return {(pair.outgoing, pair.incoming) for pair in find_pairs(items, KINDS)}


def test_monthly_card_settlement_pairs_with_the_card_side_payment():
    items = [booking(1, CHECKING, "2025-03-02", -45612, "DKB AG", "Kreditkartenabrechnung 02/2025"),
             booking(2, CARD, "2025-03-04", 45612, "", "Ausgleich Kreditkarte"),
             booking(3, CARD, "2025-02-11", -2999, "AMAZON", "Amazon Marketplace")]
    assert pairs(items) == {(1, 2)}


def test_paypal_bank_debit_pairs_with_the_paypal_top_up():
    items = [booking(1, CHECKING, "2025-05-10", -1099, "PayPal Europe S.a.r.l. et Cie S.C.A", "PP.1234.PP . Spotify"),
             booking(2, PAYPAL, "2025-05-09", 1099, "", "Bankgutschrift auf PayPal-Konto"),
             booking(3, PAYPAL, "2025-05-09", -1099, "Spotify AB", "Allgemeine Zahlung")]
    assert pairs(items) == {(1, 2)}


def test_a_refund_of_the_same_size_is_not_a_settlement():
    items = [booking(1, CHECKING, "2025-03-02", -2999, "REWE Markt GmbH", "Einkauf"),
             booking(2, CARD, "2025-03-03", 2999, "ZALANDO", "Gutschrift Retoure")]
    assert pairs(items) == set()


def test_a_card_purchase_never_pairs_with_money_coming_in_elsewhere():
    """Nearly every card booking names the card ("VISA ..."); money still only reaches a card, never leaves it."""
    items = [booking(1, CARD, "2025-03-02", -5000, "", "VISA REWE MARKT"),
             booking(2, CHECKING, "2025-03-04", 5000, "Anna Muster", "Konzertkarte", "Gutschrift")]
    assert pairs(items) == set()


def test_settlements_further_apart_than_ten_days_or_on_one_account_do_not_pair():
    far = [booking(1, CHECKING, "2025-03-01", -10000, "", "Kreditkartenabrechnung"),
           booking(2, CARD, "2025-03-20", 10000, "", "Ausgleich")]
    same = [booking(1, CARD, "2025-03-01", -10000, "", "Kreditkartenabrechnung"),
            booking(2, CARD, "2025-03-02", 10000, "", "Ausgleich"),
            booking(3, CHECKING, "2025-03-02", -5, "", "")]
    assert pairs(far) == set()
    assert pairs(same) == set()


def test_each_card_payment_is_used_once_and_the_nearest_wins():
    items = [booking(1, CHECKING, "2025-03-01", -5000, "", "Kreditkartenabrechnung"),
             booking(2, CHECKING, "2025-04-01", -5000, "", "Kreditkartenabrechnung"),
             booking(3, CARD, "2025-03-02", 5000, "", "Einzahlung"),
             booking(4, CARD, "2025-04-03", 5000, "", "Einzahlung")]
    assert pairs(items) == {(1, 3), (2, 4)}


def test_the_same_number_in_another_currency_is_not_a_settlement():
    items = [booking(1, CHECKING, "2025-03-01", -10000, "", "Kreditkartenabrechnung"),
             booking(2, CARD, "2025-03-02", 10000, "", "Ausgleich", currency="USD")]
    assert pairs(items) == set()


def test_two_checking_accounts_are_left_to_the_iban_rule():
    items = [booking(1, CHECKING, "2025-03-01", -20000, "", "Umbuchung"),
             booking(2, SAVINGS, "2025-03-01", 20000, "", "Umbuchung")]
    assert pairs(items) == set()
