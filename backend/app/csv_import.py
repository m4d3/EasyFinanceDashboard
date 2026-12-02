"""Parse German bank and credit-card CSV exports into neutral transaction rows.

Pure functions only: the caller hands in the file's bytes, nothing here touches the filesystem,
so the original export is never opened for writing. German banks share no CSV standard; a
profile from bank_profiles.py recognises each known layout by its header, and the generic column
aliases below read layouts no profile names. A file may hold several tables (comdirect puts the
checking account and the Visa card in one export): every header line starts a new table.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import hashlib
import io
import re

from .bank_profiles import GENERIC, KIND_LABELS, PROFILES, Profile

# Normalised header -> field. Normalisation lowercases, folds umlauts and drops everything that
# is not a letter or digit ("Betrag (€)" -> "betrag"). Alias order is priority order.
ALIASES: dict[str, tuple[str, ...]] = {
    "account_name": ("bezeichnungauftragskonto", "kontobezeichnung", "accountname", "kontoname"),
    "account_iban": ("ibanauftragskonto", "auftragskonto", "kontonummerauftragskonto", "ibanauftraggeberkonto",
                     "ibankontoinhaber"),
    "booking_date": ("buchungstag", "buchungsdatum", "buchung", "datum", "date", "bookingdate", "completeddate",
                     "belegdatum", "transaktionsdatum"),
    "value_date": ("valutadatum", "valuta", "wertstellung", "wertstellungsdatum", "valuedate", "wertstellungvaluta",
                   "wert", "umsatztag", "valutadate", "starteddate", "interestdate"),
    "counterparty": ("namezahlungsbeteiligter", "beguenstigterzahlungspflichtiger", "auftraggeberempfaenger",
                     "zahlungsempfaengerin", "zahlungspflichtigein", "zahlungspflichtiger", "empfaenger",
                     "auftraggeberbeguenstigter", "beguenstigterauftraggeber", "senderempfaenger", "partnername",
                     "zahlungsempfaenger", "counterpartyname", "senderorrecipient", "empfaenger1", "name", "payee",
                     "counterparty"),
    "counterparty_iban": ("ibanzahlungsbeteiligter", "kontonummeriban", "ibankontonummer", "partneriban",
                          "counterpartyiban", "iban",
                          "kontonummer", "accountnumber", "gegenkonto"),
    "counterparty_bic": ("bicswiftcodezahlungsbeteiligter", "bicswiftcode", "bic", "blz"),
    "booking_text": ("buchungstext", "umsatzart", "vorgang", "umsatztyp", "transaktionstyp", "transactiontype",
                     "buchungsart", "bookingtype",
                     "typ", "type", "art"),
    "purpose": ("verwendungszweck", "beschreibung", "description", "paymentreference", "memo", "reference",
                "transaktionsbeschreibung"),
    # "umsatzin0": comdirect sometimes writes the header literally as "Umsatz in {0}" (CDY).
    "amount": ("betrag", "betrageur", "umsatz", "umsatzineur", "umsatzin0", "betragineur", "amount", "amounteur",
               "betraginwaehrung", "buchungsbetrag", "brutto"),
    "debit": ("soll", "debit", "ausgang"),
    "credit": ("haben", "credit", "eingang"),
    "debit_credit": ("sollhaben", "sh"),
    "currency": ("waehrung", "currency", "whrung", "buchungswaehrung"),
    "balance": ("saldonachbuchung", "saldo", "kontostand", "balance"),
    "bank_note": ("bemerkung", "info", "notiz", "kategorie", "category"),
    "creditor_id": ("glaeubigerid", "glaeubigeridentifikation", "creditorid"),
    "mandate_ref": ("mandatsreferenz", "mandatereference"),
}
# Columns that say whether a row is booked; read beside the fields above, never instead of them.
STATUS_HEADERS = ("status", "state", "buchungsstatus", "info")
# Values meaning "not (or no longer) booked": DKB, Sparkasse, comdirect, Revolut, PayPal wording.
PENDING_WORDS = re.compile(r"vorgemerkt|pending|\boffen\b|nicht gebucht|ausstehend|in bearbeitung|reverted|declined|"
                           r"storniert|abgelehnt|fehlgeschlagen|zur(?:ü|ue)ckgenommen|failed|cancel", re.IGNORECASE)
IBAN_PATTERN = re.compile(r"\b([A-Z]{2}\d{2}[A-Z0-9]{11,30})\b")
# Preambles print the IBAN in groups of four ("DE89 3704 0044 ..."); numeric BBANs cover DE and AT.
SPACED_IBAN_PATTERN = re.compile(r"\b([A-Z]{2}\d{2}(?: \d{4}){2,6}(?: \d{1,4})?)\b")
# A masked card number: "4930 **** **** 1234", "4930********1234", "XXXX XXXX XXXX 1234".
# Sparkasse card files mask with underscores in the file name ("umsatz-1234________1234-...").
CARD_PATTERN = re.compile(r"(?:\d{4}|[X*•_]{4})[ -]?[X*•_]{4}[ -]?[X*•_]{4}[ -]?(\d{4})", re.IGNORECASE)
SEPA_TAG = re.compile(r"\b(EREF|KREF|MREF|CRED|DEBT|SVWZ|ABWA|ABWE|IBAN|BIC|COAM|OAMT)\+")
# Balance lines inside or after a section: comdirect, Deutsche Bank, VR-Banking wording.
FOOTER_LABEL = re.compile(r"(?:alter |neuer )?kontostand\b|(?:anfangs|end)?saldo\b", re.IGNORECASE)
# Payee hidden in one text column (comdirect, Commerzbank, card statements).
NAMED_PARTY = re.compile(r"(?:Auftraggeber|Empf(?:ä|ae)nger|Zahlungsempf(?:ä|ae)nger|Zahlungspflichtiger|"
                         r"Beg(?:ü|ue)nstigter)\s*:\s*(.+?)(?=\s+(?:Kto/IBAN|IBAN|BLZ/BIC|BIC|Buchungstext|Ref\.|"
                         r"Verwendungszweck)\b|$)", re.IGNORECASE)
CARD_NOISE = re.compile(r"^(?:VISA(?: Debit)?|MASTERCARD|DEBITK\.?\s*\d*|Kartenzahlung|girocard|EC|POS|"
                        r"SumUp\s*\*|SQ\s*\*|IZ\s*\*|PAYPAL\s*\*|To|From|Payment from)\s+", re.IGNORECASE)


class CsvFormatError(ValueError):
    """The file is not a bank export this parser understands; the message says what to do."""


@dataclass(frozen=True)
class ParsedRow:
    account_iban: str
    account_name: str
    booking_date: str
    value_date: str
    counterparty: str
    counterparty_iban: str
    counterparty_bic: str
    booking_text: str
    purpose: str
    amount_cents: int
    currency: str
    balance_cents: int | None
    bank_note: str
    creditor_id: str
    mandate_ref: str
    fingerprint: str = ""


@dataclass(frozen=True)
class AccountInfo:
    """`key` is what bookings store as account_iban: the IBAN, or `card:<bank>:<last four>` and
    `wallet:<bank>` for exports that carry no IBAN."""
    key: str
    name: str
    kind: str
    bank: str


@dataclass
class ParseResult:
    format: str
    rows: list[ParsedRow]
    skipped: list[str] = field(default_factory=list)
    pending: int = 0
    accounts: list[AccountInfo] = field(default_factory=list)
    invertible: bool = False
    inverted: bool = False


def normalise_header(name: str) -> str:
    folded = name.strip().lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"[^a-z0-9]", "", folded)


def decode(content: bytes) -> str:
    """UTF-8 first (with or without BOM); German banks that are not UTF-8 export Windows-1252."""
    if content[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return content.decode("utf-16")  # HypoVereinsbank's Umsatzliste (TRN)
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")


def parse_amount(text: str) -> int | None:
    """German or English decimal notation -> integer cents; None for an empty cell."""
    cleaned = re.sub(r"[^\d,.\-+]", "", text.strip())
    if not cleaned or cleaned in {"-", "+"}:
        return None
    if cleaned.endswith("-") and not cleaned.startswith("-"):
        cleaned = "-" + cleaned[:-1]  # some card exports write "12,34-"
    if "," in cleaned and "." in cleaned:
        decimal_mark = "," if cleaned.rfind(",") > cleaned.rfind(".") else "."
    elif "," in cleaned:
        decimal_mark = ","
    elif re.fullmatch(r"[-+]?\d{1,3}(\.\d{3})+", cleaned):
        decimal_mark = ","  # "1.234" in a German export is one thousand two hundred thirty-four
    else:
        decimal_mark = "."
    thousands = "." if decimal_mark == "," else ","
    canonical = cleaned.replace(thousands, "").replace(decimal_mark, ".")
    try:
        return int((Decimal(canonical) * 100).quantize(Decimal(1)))
    except InvalidOperation:
        raise CsvFormatError(f"Cannot read the amount '{text}'. Expected a number such as -12,34.") from None


DATE_PATTERNS = ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d %H:%M:%S",
                 "%Y-%m-%d %H:%M", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%Y-%m-%dT%H:%M:%S")


DATE_TOKEN = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}[./]\d{1,2}[./]\d{2,4}")


def parse_date(text: str) -> str:
    value = text.strip()
    token = DATE_TOKEN.search(value)
    if token and token.group(0) != value:
        value = token.group(0)
    for pattern in DATE_PATTERNS:
        try:
            return datetime.strptime(value, pattern).date().isoformat()
        except ValueError:
            continue
    raise CsvFormatError(f"Cannot read the date '{text}'. Expected a date such as 31.12.2025.")


def sniff_delimiter(lines: list[str]) -> str:
    sample = "\n".join(lines[:60])
    counts = {delimiter: sample.count(delimiter) for delimiter in (";", ",", "\t")}
    return max(counts, key=counts.get)


def columns_of(normalised: list[str], profile: Profile = GENERIC) -> dict[str, int]:
    """Field -> column index for an already normalised header."""
    mapping: dict[str, int] = {}
    for field_name in ALIASES:
        # A profile's own aliases come first; the generic ones fill the rest.
        for alias in (*profile.columns.get(field_name, ()), *ALIASES[field_name]):
            if alias in normalised and normalised.index(alias) not in mapping.values():
                mapping[field_name] = normalised.index(alias)
                break
    return mapping


def map_columns(header: list[str], profile: Profile = GENERIC) -> dict[str, int]:
    return columns_of([normalise_header(name) for name in header], profile)


# The most specific signature wins: a layout that extends another has the larger signature.
BY_SPECIFICITY = sorted(PROFILES, key=lambda item: -len(item.signature))


def profile_of(normalised: list[str]) -> Profile:
    names = set(normalised)
    return next((profile for profile in BY_SPECIFICITY if profile.signature <= names), GENERIC)


def detect(header: list[str]) -> Profile:
    return profile_of([normalise_header(name) for name in header])


def is_header(row: list[str]) -> bool:
    # Runs on every line of the file, so each cell is normalised once for both lookups. Normalising
    # twice cost 18 % of a 20 000-row parse: 1.31 s -> 1.07 s, noise +-0.03 s (2026-12-02).
    normalised = [normalise_header(name) for name in row]
    mapping = columns_of(normalised, profile_of(normalised))
    has_amount = "amount" in mapping or ("debit" in mapping and "credit" in mapping)
    return "booking_date" in mapping and has_amount


def preamble_iban(rows: list[list[str]], file_name: str) -> str:
    """Account IBAN for exports that keep it above the header (ING, DKB) or only in the file name."""
    for row in rows:
        for value in row:
            match = IBAN_PATTERN.search(value) or SPACED_IBAN_PATTERN.search(value)
            if match:
                return match.group(1).replace(" ", "")
    match = IBAN_PATTERN.search(file_name.upper())
    return match.group(1) if match else ""


def preamble_card(rows: list[list[str]], file_name: str) -> str:
    for value in [cell for row in rows for cell in row] + [file_name]:
        match = CARD_PATTERN.search(value)
        if match:
            return match.group(1)
    return ""


def column(row: list[str], index: int | None) -> str:
    """The cell at `index` with its whitespace collapsed; empty when the row has no such cell."""
    return " ".join(row[index].split()) if index is not None and index < len(row) else ""


def cell(row: list[str], mapping: dict[str, int], name: str) -> str:
    return column(row, mapping.get(name))


def row_amount(row: list[str], mapping: dict[str, int], flag_after_amount: bool = False) -> int | None:
    amount = parse_amount(cell(row, mapping, "amount")) if "amount" in mapping else None
    if amount is not None:
        indicator = cell(row, mapping, "debit_credit").upper()
        if flag_after_amount:
            indicator = column(row, mapping["amount"] + 1).upper()
        if indicator == "S" and amount > 0:
            amount = -amount
        return amount
    # Older Deutsche Bank and Postbank exports leave Betrag empty and sign Soll/Haben instead.
    debit, credit = cell(row, mapping, "debit"), cell(row, mapping, "credit")
    if not debit and not credit:
        return None
    return (parse_amount(credit) or 0) - abs(parse_amount(debit) or 0)


def payee_from_text(text: str) -> str:
    """The merchant or person inside a combined text column; empty when none is recognisable."""
    named = NAMED_PARTY.search(text)
    if named:
        return named.group(1).strip()[:80]
    cleaned = CARD_NOISE.sub("", text.strip())
    # Card texts end in references and places: "REWE SAGT DANKE 1234//BERLIN/DE" -> "REWE SAGT DANKE".
    cleaned = re.split(r"//|\s{2,}|\s\d{4,}|\sKarte\b|\sEnd-to-End|\sRef\.", cleaned, maxsplit=1)[0]
    return cleaned.strip(" ,.-")[:80]


def fingerprint(row: ParsedRow, occurrence: int) -> str:
    """Stable identity across overlapping exports. The occurrence index keeps two genuinely
    identical bookings on one day apart instead of merging them.

    Trap: changing any input here, or how the parser fills one, makes every re-imported booking
    look new and duplicates it. backend/tests/test_bank_profiles.py pins the sample export's hashes."""
    key = "|".join([row.account_iban, row.booking_date, str(row.amount_cents), row.counterparty.lower(),
                    row.counterparty_iban, row.purpose.lower(), str(row.balance_cents), str(occurrence)])
    return hashlib.sha256(key.encode()).hexdigest()[:32]


SECTION_LABEL = re.compile(r"^Ums(?:ä|ae)tze\s+(.+)$", re.IGNORECASE)


def preamble_kind(preamble: list[list[str]], kind: str) -> tuple[str, str]:
    """The account kind and label a preamble states: comdirect's "Umsätze Visa-Karte (Kreditkarte)",
    DKB's "Tagesgeld" first line. Returns the profile's kind and no label when nothing is stated."""
    for row in preamble:
        first = row[0].strip() if row else ""
        label = SECTION_LABEL.match(first)
        text = label.group(1) if label else first
        if re.search(r"kreditkarte|visa|mastercard", text, re.IGNORECASE):
            return "credit_card", text if label else ""
        if re.search(r"tagesgeld|sparkonto|festgeld", text, re.IGNORECASE):
            return "savings", text if label else ""
        if label:
            return kind, text
    return kind, ""


def account_for(profile: Profile, mapping: dict[str, int], preamble: list[list[str]], file_name: str,
                row: list[str]) -> AccountInfo:
    """The account `row` was booked on: its own IBAN column when the layout has one, else what
    the preamble or the file name says about the whole table."""
    kind, label = preamble_kind(preamble, profile.kind)
    title = f"{profile.bank} {label or KIND_LABELS[kind]}"
    iban = cell(row, mapping, "account_iban").replace(" ", "")
    if iban:
        name = cell(row, mapping, "account_name")
        return AccountInfo(iban, name or f"{title} ••{iban[-4:]}", kind, profile.bank)
    if kind in ("credit_card", "wallet"):
        last4 = preamble_card([*preamble, row], file_name)
        suffix = f":{last4}" if last4 else ""
        key = f"{'card' if kind == 'credit_card' else 'wallet'}:{profile.key}{suffix}"
        return AccountInfo(key, f"{title}{f' ••{last4}' if last4 else ''}", kind, profile.bank)
    iban = preamble_iban(preamble, file_name)
    slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
    key = iban or f"account:{profile.key}{f':{slug}' if slug else ''}"
    return AccountInfo(key, f"{title}{f' ••{iban[-4:]}' if iban else ''}", kind, profile.bank)


def sepa_purpose(text: str) -> tuple[str, str, str]:
    """Split raw SEPA tags (Sparkasse MT940): returns purpose (SVWZ+), creditor id (CRED+), mandate (MREF+)."""
    parts: dict[str, str] = {}
    pieces = SEPA_TAG.split(text)
    for tag, value in zip(pieces[1::2], pieces[2::2]):
        parts[tag] = value.strip()
    if not parts:
        return text, "", ""
    return parts.get("SVWZ", pieces[0].strip() or text), parts.get("CRED", ""), parts.get("MREF", "")


def parse_section(rows: list[list[str]], header_index: int, end: int, preamble: list[list[str]], file_name: str,
                  invert: bool | None, result: ParseResult, seen: dict[str, int]):
    header = rows[header_index]
    profile = detect(header)
    mapping = map_columns(header, profile)
    normalised = [normalise_header(name) for name in header]

    def index_of(name: str) -> int | None:
        # An unnamed column (VR-Banking's S/H flag) normalises to "", like an unset profile field.
        return normalised.index(name) if name and name in normalised else None

    status_index = next((index_of(name) for name in (profile.status_column, *STATUS_HEADERS)
                         if index_of(name) is not None), None)
    payer, payee = index_of(profile.payer), index_of(profile.payee)
    fee, skip = index_of(profile.fee_column), index_of(profile.skip_column)
    purpose_parts = [index for index, name in enumerate(normalised)
                     if profile.purpose_prefix and name.startswith(profile.purpose_prefix)]
    data = [row for row in rows[header_index + 1:end] if any(value.strip() for value in row)]
    if not data:
        return
    names_by_code: dict[str, str] = {}
    code = index_of(profile.code_column)
    if code is not None and "counterparty" in mapping:
        names_by_code = {column(row, code): cell(row, mapping, "counterparty") for row in data
                         if cell(row, mapping, "counterparty")}
    related = index_of(profile.related_column)
    # One table can hold several own accounts (Atruvia and Sparkasse name the IBAN in every row),
    # so the account is read per booking; bookings without an IBAN share the table's account.
    accounts: dict[str, AccountInfo] = {}

    def account_of(row: list[str]) -> AccountInfo:
        iban = cell(row, mapping, "account_iban").replace(" ", "")
        if iban not in accounts:
            accounts[iban] = account_for(profile, mapping, preamble, file_name, row)
            if accounts[iban].key not in {item.key for item in result.accounts}:
                result.accounts.append(accounts[iban])
        return accounts[iban]

    def flips(row: list[str]) -> bool:
        # The owner's switch exists for card statements. A combined file (comdirect) puts its giro and
        # card sections side by side, so a checking or savings booking keeps the profile's own sign.
        if invert is None or account_of(row).kind not in ("credit_card", "wallet"):
            return profile.invert
        return invert

    result.invertible = result.invertible or profile.kind == "credit_card"
    for offset, row in enumerate(data):
        line_number = header_index + 2 + offset
        booking = cell(row, mapping, "booking_date")
        if PENDING_WORDS.search(booking) or PENDING_WORDS.search(column(row, status_index)):
            result.pending += 1
            continue
        if skip is not None and column(row, skip).lower() in profile.skip_values:
            continue  # PayPal "Memo" rows record an event without moving money
        if not re.search(r"\d", booking) or FOOTER_LABEL.match(column(row, 0).strip()):
            # A footer or sum line, not a booking. comdirect's card section reads its date from the
            # second column, where "Alter Kontostand" puts the balance, so the label is checked too.
            continue
        try:
            booking_date = parse_date(booking)
            amount = row_amount(row, mapping, profile.flag_after_amount)
        except CsvFormatError as error:
            result.skipped.append(f"Line {line_number}: {error}")
            continue
        if amount is not None and fee is not None:
            amount -= abs(parse_amount(column(row, fee)) or 0)  # Trade Republic books card fees here only
        if not amount:
            # No amount: DKB's monthly "Abschluss" balance line. Zero: card authorisation holds.
            continue
        currency = cell(row, mapping, "currency") or "EUR"
        if profile.only_currency and currency != profile.only_currency:
            continue  # PayPal: the matching EUR conversion row carries what the account paid
        if flips(row):
            amount = -amount
            result.inverted = True
        counterparty = cell(row, mapping, "counterparty")
        if payer is not None or payee is not None:
            counterparty = column(row, payee if amount < 0 else payer) or counterparty
        if not counterparty and related is not None:
            counterparty = names_by_code.get(column(row, related), "")
        purpose = cell(row, mapping, "purpose")
        if purpose_parts:
            # 1822direkt cuts the purpose into 27-character chunks, mid-word: join without spaces.
            purpose = "".join(row[index] for index in purpose_parts if index < len(row)).strip()
            purpose = " ".join(purpose.split())
        purpose = "" if purpose == "-" else purpose  # N26 writes "-" for no reference
        creditor_id, mandate_ref = cell(row, mapping, "creditor_id"), cell(row, mapping, "mandate_ref")
        if profile.sepa_tags:
            purpose, tagged_creditor, tagged_mandate = sepa_purpose(purpose)
            creditor_id, mandate_ref = creditor_id or tagged_creditor, mandate_ref or tagged_mandate
        booking_text = cell(row, mapping, "booking_text")
        if not counterparty and profile.text_counterparty:
            counterparty = payee_from_text(purpose or booking_text)
        value_date = cell(row, mapping, "value_date")
        balance = cell(row, mapping, "balance")
        try:
            value_iso = parse_date(value_date) if value_date else booking_date
        except CsvFormatError:
            value_iso = booking_date
        account = account_of(row)
        entry = ParsedRow(
            account_iban=account.key,
            account_name=cell(row, mapping, "account_name") or account.name,
            booking_date=booking_date,
            value_date=value_iso,
            counterparty=counterparty,
            counterparty_iban=cell(row, mapping, "counterparty_iban").replace(" ", ""),
            counterparty_bic=cell(row, mapping, "counterparty_bic"),
            booking_text=booking_text,
            purpose=purpose,
            amount_cents=amount,
            currency=currency,
            balance_cents=parse_amount(balance) if balance else None,
            bank_note=cell(row, mapping, "bank_note"),
            creditor_id=creditor_id,
            mandate_ref=mandate_ref,
        )
        base = fingerprint(entry, 0)
        occurrence = seen.get(base, 0)
        seen[base] = occurrence + 1
        result.rows.append(replace(entry, fingerprint=fingerprint(entry, occurrence)))


def parse_csv(content: bytes, file_name: str = "", invert: bool | None = None) -> ParseResult:
    """`invert` overrides the profile's sign convention (None keeps the profile's own)."""
    text = decode(content)
    lines = text.splitlines()
    if not lines:
        raise CsvFormatError("The file is empty. Choose a CSV export that contains transactions.")
    delimiter = sniff_delimiter(lines)
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    headers = [index for index, row in enumerate(rows) if is_header(row)]
    if not headers:
        raise CsvFormatError(
            "No transaction header found. Export the account statement as CSV from online banking; "
            "the file needs at least a booking date and an amount column."
        )
    names = [detect(rows[index]).bank for index in headers]
    result = ParseResult(format=" + ".join(dict.fromkeys(name for name in names)), rows=[])
    seen: dict[str, int] = {}
    for position, header_index in enumerate(headers):
        end = headers[position + 1] if position + 1 < len(headers) else len(rows)
        # The first table owns everything above it (ING's preamble has dates in its "Zeitraum" line).
        preamble = rows[:header_index] if position == 0 else preamble_of(rows, header_index)
        parse_section(rows, header_index, end, preamble, file_name, invert, result, seen)
    return result


DATE_CELL = re.compile(r"^\s*\d{1,4}[./-]\d{1,2}[./-]\d{2,4}")


def preamble_of(rows: list[list[str]], header_index: int) -> list[list[str]]:
    """The lines just above a table, back to the previous table's last booking. Reading further
    would take a payee's IBAN from the previous table for this account's own."""
    start = header_index
    while start > 0 and not any(DATE_CELL.match(value) for value in rows[start - 1][:3]):
        start -= 1
    return rows[start:header_index]


def date_range(rows: list[ParsedRow]) -> tuple[date | None, date | None]:
    if not rows:
        return None, None
    dates = sorted(row.booking_date for row in rows)
    return date.fromisoformat(dates[0]), date.fromisoformat(dates[-1])
