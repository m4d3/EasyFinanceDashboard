"""Known German bank, card and wallet CSV layouts.

A profile is recognised by its signature: normalised header names (see csv_import.normalise_header)
that must all be present; the largest matching signature wins. A profile only states what the
generic column aliases cannot express. Layouts come from open-source importers that ship real or
anonymised exports (source keys in each comment):
  B2Y bank2ynab, FF Firefly III import-configurations/de, D2H dkb2homebank, HAB Speicherstadt/haben,
  BAN BananaAccounting Germany, YNAP you-need-a-parser, CDX beancount-comdirect, GIST daalja's
  Sparkasse gist, OFR ofxstatement-revolut, HB haushaltsbuch (reconstructed), PPF Portfolio
  Performance forum (Trade Republic), BCP beancount-paypal. Research notes: 2026-12-02.
Every profile has a synthetic fixture in backend/tests/test_bank_profiles.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

KIND_LABELS = {"checking": "Girokonto", "savings": "Tagesgeld", "credit_card": "Kreditkarte", "wallet": "Wallet"}


@dataclass(frozen=True)
class Profile:
    key: str
    bank: str
    signature: frozenset[str]
    kind: str = "checking"
    # field -> normalised header names tried before the generic aliases
    columns: Mapping[str, tuple[str, ...]] = field(default_factory=lambda: MappingProxyType({}))
    payer: str = ""                  # counterparty column for money in
    payee: str = ""                  # counterparty column for money out
    invert: bool = False             # charges are listed as positive amounts
    status_column: str = ""          # a column whose value marks pending rows (csv_import.PENDING_WORDS)
    fee_column: str = ""             # a fee charged on top of the amount
    text_counterparty: bool = False  # the payee only appears inside a text column
    only_currency: str = ""          # keep only bookings in this currency (multi-currency wallets)
    flag_after_amount: bool = False  # an unnamed S/H column right after an unsigned amount
    purpose_prefix: str = ""         # purpose split over numbered columns ("vwz0", "vwz1", ...)
    sepa_tags: bool = False          # purpose holds raw SEPA tags (EREF+ MREF+ CRED+ SVWZ+)
    skip_column: str = ""            # rows whose value here is in skip_values are not bookings
    skip_values: frozenset[str] = frozenset()
    code_column: str = ""            # this row's id, and the column naming a related row's id:
    related_column: str = ""         # a row without a counterparty takes the related row's one
    card_column: str = ""            # each row's masked card number: one statement may list several cards
    merged_before: bool = False      # earlier versions read no own-account column here and stored every
                                     # account under the table's key; Store.match moves those bookings
    account_key: str = ""            # the key of a table that names no IBAN, instead of "account:<key>"
                                     # (csv_mapping: one account per assigned layout)


def sig(*names: str) -> frozenset[str]:
    return frozenset(names)


def cols(**fields: tuple[str, ...]) -> Mapping[str, tuple[str, ...]]:
    return MappingProxyType(fields)


GENERIC = Profile("generic", "Bank CSV", sig())

PROFILES: tuple[Profile, ...] = (
    # Atruvia: Volksbanken, Raiffeisenbanken, GLS, PSD, Sparda (the owner's export; HB, FCS, FF).
    # Signed amounts, own IBAN in every row, one counterparty column.
    Profile("atruvia", "Atruvia (GLS Bank / Volksbank)",
            sig("bezeichnungauftragskonto", "ibanauftragskonto", "buchungstag", "namezahlungsbeteiligter", "betrag")),
    # Older VR-Banking export (YNAP, B2Y "DE Fiducia", FF): unsigned "Umsatz" followed by an unnamed
    # S/H column; "Auftraggeber/Zahlungsempfänger" holds the owner, the other party is the counterparty.
    Profile("vr-legacy", "Volksbank (VR-Banking, alt)",
            sig("buchungstag", "valuta", "auftraggeberzahlungsempfaenger", "empfaengerzahlungspflichtiger", "umsatz"),
            columns=cols(counterparty=("empfaengerzahlungspflichtiger",), purpose=("vorgangverwendungszweck",)),
            flag_after_amount=True),
    # Sparkasse CSV-CAMT V2/V8 (BAN, HAB, GIST, FF): Info = "Umsatz vorgemerkt" marks pending rows.
    Profile("sparkasse-camt", "Sparkasse (CSV-CAMT)",
            sig("auftragskonto", "buchungstag", "valutadatum", "beguenstigterzahlungspflichtiger", "kontonummeriban",
                "betrag"), status_column="info"),
    # Sparkasse CSV-MT940 (B2Y, HAB, FF): purpose keeps raw SEPA tags; "Kontonummer" holds the
    # counterparty IBAN and "BLZ" its BIC.
    Profile("sparkasse-mt940", "Sparkasse (CSV-MT940)",
            sig("auftragskonto", "buchungstag", "valutadatum", "beguenstigterzahlungspflichtiger", "kontonummer", "blz",
                "betrag"), status_column="info", sepa_tags=True),
    # Sparkasse / Landesbank credit card (GIST, B2Y Ostseesparkasse): sign convention unverified, so
    # the import preview offers to flip it.
    Profile("sparkasse-card", "Sparkasse Kreditkarte",
            sig("umsatzgetaetigtvon", "belegdatum", "buchungsbetrag", "transaktionsbeschreibung"),
            kind="credit_card", text_counterparty=True),
    # DKB since 2023 (D2H, HAB, BAN, FF): payer and payee in separate columns; Status "Vorgemerkt";
    # own IBAN in the first preamble line; the "IBAN" column is the counterparty's.
    Profile("dkb", "DKB", sig("buchungsdatum", "wertstellung", "status", "zahlungspflichtiger", "zahlungsempfaengerin",
                              "betrag"),
            payer="zahlungspflichtiger", payee="zahlungsempfaengerin", status_column="status"),
    # DKB until 2023 (D2H, FF).
    Profile("dkb-legacy", "DKB (alt)",
            sig("buchungstag", "wertstellung", "buchungstext", "auftraggeberbeguenstigter", "betrageur")),
    # DKB Visa since 2023 (D2H visaNew): card number in the "Karte" preamble line; settlement
    # appears as a positive "Ausgleich Kreditkarte".
    Profile("dkb-visa", "DKB Visa", sig("belegdatum", "wertstellung", "status", "beschreibung", "umsatztyp", "betrag"),
            kind="credit_card", status_column="status", text_counterparty=True),
    # DKB Visa until 2023 (D2H visa): the first column says whether the row is billed yet; both
    # billed and unbilled rows are real purchases.
    Profile("dkb-visa-legacy", "DKB Visa (alt)",
            sig("umsatzabgerechnetundnichtimsaldoenthalten", "belegdatum", "beschreibung", "betrageur"),
            kind="credit_card", text_counterparty=True),
    # ING Umsatzanzeige (HAB, YNAP, FF): own IBAN in the preamble; pending rows are never exported.
    Profile("ing", "ING", sig("buchung", "auftraggeberempfaenger", "buchungstext", "verwendungszweck", "saldo", "betrag")),
    # comdirect checking sections (CDX, CDY, GHC, YNAP): payee inside "Buchungstext"; pending rows
    # have Buchungstag "offen".
    Profile("comdirect", "comdirect", sig("buchungstag", "wertstellungvaluta", "vorgang", "buchungstext", "umsatzineur"),
            columns=cols(booking_text=("vorgang",), purpose=("buchungstext",)), text_counterparty=True),
    # comdirect Visa section of the same file (CDX): Umsatztag is the purchase date.
    Profile("comdirect-visa", "comdirect Visa",
            sig("buchungstag", "umsatztag", "vorgang", "referenz", "buchungstext", "umsatzineur"),
            kind="credit_card", columns=cols(booking_date=("umsatztag",), booking_text=("vorgang",),
                                             purpose=("buchungstext",)),
            status_column="buchungstag", text_counterparty=True),
    # Commerzbank until ~2023 (B2Y): payee and references inside "Buchungstext".
    Profile("commerzbank-legacy", "Commerzbank (alt)",
            sig("buchungstag", "wertstellung", "umsatzart", "buchungstext", "betrag", "ibanauftraggeberkonto"),
            columns=cols(booking_text=("umsatzart",), purpose=("buchungstext",)), text_counterparty=True),
    # Commerzbank current (HAB): sender and recipient columns picked by direction.
    Profile("commerzbank", "Commerzbank",
            sig("buchungstag", "wertstellung", "umsatzart", "betrag", "ibankontoinhaber", "sender"),
            columns=cols(account_iban=("ibankontoinhaber",), booking_text=("umsatzart",)),
            payer="sender", payee="empfaenger"),
    # Deutsche Bank, Postbank, norisbank (one export since 2024; BAN, HAB): own IBAN in the
    # preamble, "Kontostand" footer. The older variant leaves "Betrag" empty and signs Soll/Haben.
    Profile("deutsche-bank", "Deutsche Bank / Postbank / norisbank",
            sig("buchungstag", "wert", "umsatzart", "beguenstigterauftraggeber", "verwendungszweck", "soll", "haben"),
            columns=cols(booking_text=("umsatzart",))),
    # 1822direkt (YNAP): signed amount in a column named "Soll/Haben"; purpose in Vwz.0..Vwz.17.
    Profile("1822direkt", "1822direkt",
            sig("kontonummer", "datumzeit", "buchungstag", "sollhaben", "empfaengerauftraggebername"),
            columns=cols(account_iban=("kontonummer",), amount=("sollhaben",), booking_text=("buchungsart",),
                         counterparty=("empfaengerauftraggebername",),
                         counterparty_iban=("empfaengerauftraggeberiban",),
                         counterparty_bic=("empfaengerauftraggeberbic",)),
            purpose_prefix="vwz"),
    # N26 since ~2023 (HAB).
    Profile("n26", "N26", sig("bookingdate", "valuedate", "partnername", "partneriban", "amounteur")),
    # N26 2019-2022 English (YNAP, FF) and the old German UI (B2Y).
    Profile("n26-legacy", "N26", sig("date", "payee", "accountnumber", "transactiontype", "amounteur")),
    Profile("n26-de", "N26", sig("datum", "empfaenger", "kontonummer", "transaktionstyp", "betrageur")),
    # Revolut (OFR): only State COMPLETED is booked; Fee is charged on top.
    Profile("revolut", "Revolut", sig("type", "product", "starteddate", "completeddate", "amount", "fee", "state"),
            columns=cols(purpose=("description",)), status_column="state", fee_column="fee", text_counterparty=True),
    # bunq English and Dutch (B2Y): "Account" is the own IBAN, "Counterparty" the other IBAN.
    Profile("bunq", "bunq", sig("date", "amount", "account", "counterparty", "name", "description"),
            columns=cols(account_iban=("account",), counterparty_iban=("counterparty",), counterparty=("name",))),
    Profile("bunq-nl", "bunq", sig("datum", "bedrag", "rekening", "tegenrekening", "naam", "omschrijving"),
            columns=cols(amount=("bedrag",), account_iban=("rekening",), counterparty_iban=("tegenrekening",),
                         counterparty=("naam",), purpose=("omschrijving",))),
    # Tomorrow (FF README; header reconstructed from its field list).
    Profile("tomorrow", "Tomorrow", sig("bookingdate", "valutadate", "senderorrecipient", "bookingtype", "amount"),
            columns=cols(value_date=("valutadate",), counterparty=("senderorrecipient",),
                         booking_text=("bookingtype",))),
    # Trade Republic cash account export since April 2026 (PPF, TRD).
    Profile("trade-republic", "Trade Republic",
            sig("datetime", "date", "accounttype", "category", "type", "amount", "fee", "counterpartyname"),
            columns=cols(counterparty=("counterpartyname",), counterparty_iban=("counterpartyiban",),
                         purpose=("paymentreference", "description"), booking_text=("type",)),
            fee_column="fee", text_counterparty=True),
    # C24 (HAB): "Zahlungsempfänger" is the counterparty in both directions. One export holds the main
    # account and its pockets: "Kontonummer" and "Kontoname" are the own account's, "IBAN" the payee's.
    Profile("c24", "C24", sig("transaktionstyp", "buchungsdatum", "karteneinsatz", "betrag", "zahlungsempfaenger"),
            columns=cols(counterparty=("zahlungsempfaenger",), account_iban=("kontonummer",)), merged_before=True),
    # American Express Germany (HB reconstruction): charges positive, payments negative.
    Profile("amex", "American Express", sig("datum", "beschreibung", "karteninhaber", "konto", "betrag"),
            kind="credit_card", invert=True, text_counterparty=True),
    # Barclaycard Germany exports Excel only; a sheet saved as CSV has this header (FF, GHC).
    Profile("barclaycard", "Barclaycard", sig("referenznummer", "buchungsdatum", "betrag", "beschreibung",
                                               "kartennummer", "originalbetrag"),
            kind="credit_card", columns=cols(booking_text=("typ",)), text_counterparty=True, card_column="kartennummer"),
    # PayPal activity export, German (HB, BCP): Netto is what moves; only completed rows count;
    # "Memo" rows change no balance; currency conversions take the merchant from the related row.
    Profile("paypal", "PayPal", sig("datum", "uhrzeit", "zeitzone", "name", "typ", "status", "brutto", "netto"),
            kind="wallet", columns=cols(amount=("netto", "brutto"), booking_text=("typ",), purpose=("betreff",)),
            status_column="status", only_currency="EUR", skip_column="auswirkungaufguthaben",
            skip_values=frozenset({"memo"}), code_column="transaktionscode", related_column="zugehoerigertransaktionscode"),
)
