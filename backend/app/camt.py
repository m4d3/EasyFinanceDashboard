"""Read ISO 20022 CAMT.053 bank statements into the same neutral rows the CSV parser produces.

CAMT.053 is the end-of-day account statement German banks offer as XML under the Deutsche
Kreditwirtschaft (DK) specification, version camt.053.001.02 and later. Unlike their CSV exports it
is one layout for every bank: each statement (Stmt) names its own account, each entry (Ntry) is one
booking, and a batch entry lists its single transactions (NtryDtls/TxDtls), which become one row each.
Pure functions only, like csv_import: the caller hands in the bytes.

The file is untrusted input. It is parsed by the standard library's expat, which refuses a document
type declaration (DOCTYPE) the moment it starts, before any of it is read: without one no entity can
be declared, so neither an entity expansion bomb nor an external entity (a file or address read while
parsing) can occur, and nothing is ever fetched. The upload's size is capped where every file's is,
models.CsvUpload.content_base64.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
import re
from xml.etree.ElementTree import Element, TreeBuilder
from xml.parsers import expat

from .bank_profiles import KIND_LABELS
from .csv_import import AccountInfo, ParsedRow, ParseResult, decode, identified, normalise_currency
from .messages import MessageCode, Unprocessable

FORMAT = "CAMT.053"
# camt.053.001.02 is the DK version most banks export; .04 to .13 move a few elements (see party()).
STATEMENT_NAMESPACE = re.compile(r"urn:iso:std:iso:20022:tech:xsd:camt\.053\.001\.\d{2}")
# ISO 20022 ExternalCashAccountType1Code -> this app's account kinds; any other code is a checking account.
ACCOUNT_KINDS = {"CACC": "checking", "SVGS": "savings", "CARD": "credit_card"}
# ActiveOrHistoricCurrencyAndAmount: an unsigned decimal with at most 18 digits, 5 of them fractional.
AMOUNT = re.compile(r"\d{1,18}(?:\.\d{1,5})?")
SIGNS = {"CRDT": 1, "DBIT": -1}
# Elements whose line a skipped-line diagnostic names. expat knows the line only while it reads one.
LINE_TAGS = frozenset({"Ntry", "TxDtls"})
# Enough of the file to see its first character behind a byte order mark and leading blank lines.
SNIFF_BYTES = 256


class CamtFormatError(Unprocessable, ValueError):
    """The XML file is not a CAMT.053 statement this parser reads; the message says what to do."""


def is_xml(content: bytes) -> bool:
    """Whether an upload is XML rather than a CSV export: its first character is '<', which no bank's
    CSV starts with. Decided by content, never by the file name, so a renamed file still parses."""
    return decode(content[:SNIFF_BYTES]).lstrip().startswith("<")


def read_tree(content: bytes) -> tuple[Element, str, dict[Element, int]]:
    """The document's root with namespaces stripped from every tag, the root's namespace, and the
    line each LINE_TAGS element starts on."""
    builder = TreeBuilder()
    lines: dict[Element, int] = {}
    root_namespace: list[str] = []
    parser = expat.ParserCreate(namespace_separator="}")
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)

    def refuse(*_):
        raise CamtFormatError(MessageCode.XML_DOCTYPE_REFUSED)

    def start(name: str, attributes: dict[str, str]) -> None:
        namespace, _, tag = name.rpartition("}")
        if not root_namespace:
            root_namespace.append(namespace)
        element = builder.start(tag, {key.rpartition("}")[2]: value for key, value in attributes.items()})
        if tag in LINE_TAGS:
            lines[element] = parser.CurrentLineNumber

    parser.StartDoctypeDeclHandler = refuse
    # A second lock: an entity can only be declared inside a DOCTYPE, which the line above refuses first.
    parser.EntityDeclHandler = refuse
    parser.StartElementHandler = start
    parser.EndElementHandler = lambda name: builder.end(name.rpartition("}")[2])
    parser.CharacterDataHandler = builder.data
    try:
        parser.Parse(content, True)
    except expat.ExpatError as error:
        raise CamtFormatError(MessageCode.XML_DAMAGED, line=error.lineno) from None
    return builder.close(), root_namespace[0], lines


def text(element: Element | None, path: str) -> str:
    """The text at `path` below `element` with its whitespace collapsed; empty when either is missing."""
    found = element.find(path) if element is not None else None
    return " ".join((found.text or "").split()) if found is not None else ""


def party(parties: Element | None, role: str) -> Element | None:
    """A party of the transaction; camt.053.001.08 and later wrap its name and id in a Pty element."""
    found = parties.find(role) if parties is not None else None
    if found is None:
        return None
    wrapped = found.find("Pty")
    return found if wrapped is None else wrapped


def bic(agent: Element | None) -> str:
    return text(agent, "FinInstnId/BIC") or text(agent, "FinInstnId/BICFI")  # BICFI from .04 on


def account_of(statement: Element) -> AccountInfo:
    account = statement.find("Acct")
    iban = text(account, "Id/IBAN")
    key = iban or f"account:camt:{text(account, 'Id/Othr/Id')}"
    kind = ACCOUNT_KINDS.get(text(account, "Tp/Cd"), "checking")
    bank = text(account, "Svcr/FinInstnId/Nm") or bic(account.find("Svcr") if account is not None else None)
    name = text(account, "Nm") or f"{bank or FORMAT} {KIND_LABELS[kind]}{f' ••{iban[-4:]}' if iban else ''}"
    return AccountInfo(key, name, kind, bank or FORMAT)


def booking_day(entry: Element, path: str) -> str:
    """The ISO date of BookgDt or ValDt, written as a date or a date and time; empty when absent."""
    written = text(entry, f"{path}/Dt") or text(entry, f"{path}/DtTm")
    try:
        return date.fromisoformat(written[:10]).isoformat() if written else ""
    except ValueError:
        raise CamtFormatError(MessageCode.DATE_UNREADABLE, text=written) from None


def signed_cents(amount: Element | None, indicator: str) -> int:
    """An amount in cents, negative for a debit. The schema writes it unsigned, with a dot and at most
    five decimals; CdtDbtInd carries the direction."""
    written = " ".join((amount.text or "").split()) if amount is not None else ""
    if not AMOUNT.fullmatch(written) or indicator not in SIGNS:
        raise CamtFormatError(MessageCode.AMOUNT_UNREADABLE, text=f"{written} {indicator}".strip())
    return int((Decimal(written) * 100).quantize(Decimal(1))) * SIGNS[indicator]


def transaction_amount(transaction: Element) -> Element | None:
    """A single transaction's own amount: TxDtls/Amt from .04 on, AmtDtls/TxAmt/Amt in .02."""
    found = transaction.find("Amt")
    return found if found is not None else transaction.find("AmtDtls/TxAmt/Amt")


def parse_camt(content: bytes) -> ParseResult:
    root, namespace, lines = read_tree(content)
    statements = root.findall("BkToCstmrStmt/Stmt")
    if root.tag != "Document" or not STATEMENT_NAMESPACE.fullmatch(namespace) or not statements:
        raise CamtFormatError(MessageCode.XML_NOT_CAMT053)
    result = ParseResult(format=FORMAT, rows=[])
    seen: dict[str, int] = {}
    for statement in statements:
        account = account_of(statement)
        if account.key not in {item.key for item in result.accounts}:
            result.accounts.append(account)
        for entry in statement.iterfind("Ntry"):
            read_entry(entry, account, lines, result, seen)
    return result


def read_entry(entry: Element, account: AccountInfo, lines: dict[Element, int], result: ParseResult,
               seen: dict[str, int]) -> None:
    status = text(entry, "Sts/Cd") or text(entry, "Sts")  # a code element from .08 on, plain text before
    if status == "PDNG":
        result.pending += 1
        return
    if status and status != "BOOK":
        return  # INFO: told for information, never booked
    try:
        booking_date = booking_day(entry, "BookgDt")
        if not booking_date:
            raise CamtFormatError(MessageCode.DATE_UNREADABLE, text="")
    except CamtFormatError as error:
        result.skip(lines[entry], error.code, error.params)
        return
    try:
        value_date = booking_day(entry, "ValDt") or booking_date
    except CamtFormatError:
        value_date = booking_date  # as the CSV parser does: the booking date is what the owner reads
    transactions = entry.findall("NtryDtls/TxDtls")
    # A batch (a collective transfer, a payroll) lists each transaction with its own amount; a batch
    # without them can only be booked as the one entry it is.
    split = len(transactions) > 1 and all(transaction_amount(item) is not None for item in transactions)
    parts = [(item, transaction_amount(item), lines[item]) for item in transactions] if split else \
        [(transactions[0] if len(transactions) == 1 else None, entry.find("Amt"), lines[entry])]
    for transaction, amount, line in parts:
        indicator = text(transaction, "CdtDbtInd") or text(entry, "CdtDbtInd")
        try:
            amount_cents = signed_cents(amount, indicator)
        except CamtFormatError as error:
            result.skip(line, error.code, error.params)
            continue
        if not amount_cents:
            continue  # nothing moved; the CSV parser skips a zero amount too
        written_currency = amount.get("Ccy", "")
        currency = normalise_currency(written_currency)
        if not currency:
            result.skip(line, MessageCode.CURRENCY_UNKNOWN, {"currency": written_currency})
            continue
        fields = transaction_row(entry, transaction, account, amount_cents < 0)
        row = ParsedRow(booking_date=booking_date, value_date=value_date, amount_cents=amount_cents,
                        currency=currency, **fields)
        result.rows.append(identified(row, seen))


def transaction_row(entry: Element, transaction: Element | None, account: AccountInfo, debit: bool) -> dict:
    """The fields of one row besides its dates and amount. The counterparty is the creditor of a debit and the
    debtor of a credit; a reversal (a returned direct debit) books the opposite way but keeps the
    original parties, so there it is the other one."""
    reversal = text(entry, "RvslInd").lower() == "true"
    role = "Cdtr" if debit != reversal else "Dbtr"
    parties = transaction.find("RltdPties") if transaction is not None else None
    counterparty = party(parties, role)
    remittance = transaction.find("RmtInf") if transaction is not None else None
    lines_of_purpose = [" ".join((item.text or "").split()) for item in remittance.iterfind("Ustrd")] \
        if remittance is not None else []
    purpose = " ".join(part for part in lines_of_purpose if part) or text(remittance, "Strd/CdtrRefInf/Ref")
    return {
        "account_iban": account.key,
        "account_name": account.name,
        "counterparty": text(counterparty, "Nm") or text(party(parties, f"Ultmt{role}"), "Nm"),
        "counterparty_iban": text(parties, f"{role}Acct/Id/IBAN"),
        "counterparty_bic": bic(transaction.find(f"RltdAgts/{role}Agt") if transaction is not None else None),
        "booking_text": text(transaction, "AddtlTxInf") or text(entry, "AddtlNtryInf"),
        "purpose": purpose,
        "balance_cents": None,
        "bank_note": "",
        # Only a direct debit's creditor carries a SEPA creditor identifier, under its private id.
        "creditor_id": text(counterparty, "Id/PrvtId/Othr/Id") if role == "Cdtr" else "",
        "mandate_ref": text(transaction, "Refs/MndtId"),
    }
