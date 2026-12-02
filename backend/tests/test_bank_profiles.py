"""One synthetic export per supported layout. Headers, preambles and footers follow the sources named
in backend/app/bank_profiles.py; every value is invented. Each fixture must parse to the expected
bank, account, signed amounts and counterparties, and must skip its pending rows."""
import hashlib
from dataclasses import dataclass, field

import pytest

from backend.app.csv_import import parse_csv
from backend.tests.sample_export import export

NBSP = " "


@dataclass
class Case:
    text: str
    encoding: str = "cp1252"
    file_name: str = "export.csv"
    format: str = ""
    accounts: list[tuple[str, str]] = field(default_factory=list)   # (key, kind)
    rows: list[tuple[str, int, str]] = field(default_factory=list)  # (date, cents, counterparty prefix) in file order
    pending: int = 0


def lines(*items: str) -> str:
    return "\r\n".join(items) + "\r\n"


PAYPAL_HEADER = ",".join(f'"{name}"' for name in [
    "Datum", "Uhrzeit", "Zeitzone", "Name", "Typ", "Status", "Währung", "Brutto", "Gebühr", "Netto",
    "Absender E-Mail-Adresse", "Empfänger E-Mail-Adresse", "Transaktionscode", "Lieferadresse", "Adress-Status",
    "Artikelbezeichnung", "Artikelnummer", "Betrag für Versandkosten", "Versicherungsbetrag", "Umsatzsteuer",
    "Option 1 Name", "Option 1 Wert", "Option 2 Name", "Option 2 Wert", "Zugehöriger Transaktionscode",
    "Rechnungsnummer", "Zollnummer", "Anzahl", "Empfangsnummer", "Guthaben", "Adresszeile 1", "Adresszusatz", "Ort",
    "Bundesland", "PLZ", "Land", "Telefon", "Betreff", "Hinweis", "Ländervorwahl", "Auswirkung auf Guthaben"])


def paypal_row(day, name, kind, status, currency, net, code, related, effect):
    values = [day, "10:00:00", "Europe/Berlin", name, kind, status, currency, net, "0,00", net, "me@example.org", "",
              code, "", "", "", "", "", "", "", "", "", "", "", related, "", "", "", "", "", "", "", "", "", "", "",
              "", "", "", "", effect]
    return ",".join(f'"{value}"' for value in values)


CASES = {
    "sparkasse-camt": Case(lines(
        '"Auftragskonto";"Buchungstag";"Valutadatum";"Buchungstext";"Verwendungszweck";"Glaeubiger ID";"Mandatsreferenz";'
        '"Kundenreferenz (End-to-End)";"Sammlerreferenz";"Lastschrift Ursprungsbetrag";"Auslagenersatz Ruecklastschrift";'
        '"Beguenstigter/Zahlungspflichtiger";"Kontonummer/IBAN";"BIC (SWIFT-Code)";"Betrag";"Waehrung";"Info"',
        '"DE12500105170648489890";"03.02.25";"03.02.25";"FOLGELASTSCHRIFT";"Strom Abschlag Februar";"DE98ZZZ09999999999";'
        '"SWB-778";"";"";"";"";"Stadtwerke Beispielstadt";"DE02100100100006820101";"PBNKDEFFXXX";"-78,00";"EUR";"Umsatz gebucht"',
        '"DE12500105170648489890";"04.02.25";"04.02.25";"KARTENZAHLUNG";"REWE SAGT DANKE";"";"";"";"";"";"";'
        '"REWE Markt GmbH";"";"";"-23,45";"EUR";"Umsatz vorgemerkt"',
        '"DE12500105170648489890";"28.01.25";"28.01.25";"GUTSCHR. UEBERWEISUNG";"Gehalt Januar";"";"";"";"";"";"";'
        '"Nordlicht Software GmbH";"DE75512108001245126199";"";"3.200,00";"EUR";"Umsatz gebucht"'),
        format="Sparkasse (CSV-CAMT)", accounts=[("DE12500105170648489890", "checking")],
        rows=[("2025-02-03", -7800, "Stadtwerke"), ("2025-01-28", 320000, "Nordlicht")], pending=1),
    "sparkasse-mt940": Case(lines(
        '"Auftragskonto";"Buchungstag";"Valutadatum";"Buchungstext";"Verwendungszweck";"Beguenstigter/Zahlungspflichtiger";'
        '"Kontonummer";"BLZ";"Betrag";"Waehrung";"Info"',
        '"DE12500105170648489890";"01.03.25";"01.03.25";"LASTSCHRIFT";"EREF+NFX-2025-03 MREF+NFX-123 '
        'CRED+NL07ZZZ000000000000 SVWZ+Netflix Monatsabo";"Netflix International B.V.";"NL91ABNA0417164300";"ABNANL2A";'
        '"-13,99";"EUR";"Umsatz gebucht"',
        '"DE12500105170648489890";"03.03.25";"03.03.25";"EIGENE KREDITKARTENABRECHN.";"SVWZ+Kreditkartenabrechnung 02/2025";'
        '"Sparkasse";"";"";"-456,12";"EUR";"Umsatz gebucht"'),
        format="Sparkasse (CSV-MT940)", accounts=[("DE12500105170648489890", "checking")],
        rows=[("2025-03-01", -1399, "Netflix"), ("2025-03-03", -45612, "Sparkasse")]),
    "sparkasse-card": Case(lines(
        '"Umsatz getätigt von";"Belegdatum";"Buchungsdatum";"Originalbetrag";"Originalwährung";"Umrechnungskurs";'
        '"Buchungsbetrag";"Buchungswährung";"Transaktionsbeschreibung";"Transaktionsbeschreibung Zusatz";"Buchungsreferenz";'
        '"Gebührenschlüssel";"Länderkennzeichen";"BAR-Entgelt+Buchungsreferenz";"AEE+Buchungsreferenz";"Abrechnungskennzeichen"',
        '"Hauptkarte";"10.02.25";"11.02.25";"-29,99";"EUR";"";"-29,99";"EUR";"AMAZON EU SARL";"";"4711";"";"LU";"";"";""'),
        encoding="iso-8859-15", file_name="umsatz-1234________5678-20250301.csv", format="Sparkasse Kreditkarte",
        accounts=[("card:sparkasse-card:5678", "credit_card")], rows=[("2025-02-11", -2999, "AMAZON EU SARL")]),
    "dkb": Case(lines(
        '"Girokonto";"DE12 1203 0000 1234 5678 90"', '""', f'"Kontostand vom 01.03.2025:";"2.418,72{NBSP}€"', '""',
        '"Buchungsdatum";"Wertstellung";"Status";"Zahlungspflichtige*r";"Zahlungsempfänger*in";"Verwendungszweck";'
        '"Umsatztyp";"IBAN";"Betrag (€)";"Gläubiger-ID";"Mandatsreferenz";"Kundenreferenz"',
        f'"28.02.25";"28.02.25";"Gebucht";"Nordlicht Software GmbH";"Max Mustermann";"Gehalt Februar";"Eingang";'
        f'"DE75512108001245126199";"3.200,00{NBSP}€";"";"";""',
        '"27.02.25";"27.02.25";"Gebucht";"Max Mustermann";"REWE Markt GmbH";"Einkauf";"Ausgang";"";"-42,10 €";"";"";""',
        '"01.03.25";"01.03.25";"Vorgemerkt";"Max Mustermann";"Hausverwaltung Sonnenhof";"Miete";"Ausgang";'
        '"DE44500105175407324931";"-950,00";"";"";""'),
        encoding="utf-8-sig", format="DKB", accounts=[("DE12120300001234567890", "checking")],
        rows=[("2025-02-28", 320000, "Nordlicht"), ("2025-02-27", -4210, "REWE")], pending=1),
    "dkb-tagesgeld": Case(lines(
        '"Tagesgeld";"DE12 1203 0000 1234 5678 91"', '""',
        '"Buchungsdatum";"Wertstellung";"Status";"Zahlungspflichtige*r";"Zahlungsempfänger*in";"Verwendungszweck";'
        '"Umsatztyp";"IBAN";"Betrag (€)";"Gläubiger-ID";"Mandatsreferenz";"Kundenreferenz"',
        '"31.03.25";"31.03.25";"Gebucht";"DKB AG";"Max Mustermann";"Zinsen";"Eingang";"";"1,23 €";"";"";""'),
        encoding="utf-8-sig", format="DKB", accounts=[("DE12120300001234567891", "savings")],
        rows=[("2025-03-31", 123, "DKB AG")]),
    "dkb-legacy": Case(lines(
        '"Kontonummer:";"DE12120300001234567890 / Girokonto";', '', '"Von:";"01.02.2023";', '"Bis:";"28.02.2023";',
        '"Kontostand vom 28.02.2023:";"1.234,56 EUR";', '',
        '"Buchungstag";"Wertstellung";"Buchungstext";"Auftraggeber / Begünstigter";"Verwendungszweck";"Kontonummer";"BLZ";'
        '"Betrag (EUR)";"Gläubiger-ID";"Mandatsreferenz";"Kundenreferenz";',
        '"01.02.2023";"01.02.2023";"Lastschrift";"Stadtwerke Beispielstadt";"Abschlag Strom";"DE02100100100006820101";'
        '"PBNKDEFFXXX";"-78,00";"DE98ZZZ09999999999";"SWB-778";"";',
        '"01.02.2023";"01.02.2023";"Abschluss";"";"";"";"";"";"";"";"";'),
        format="DKB (alt)", accounts=[("DE12120300001234567890", "checking")], rows=[("2023-02-01", -7800, "Stadtwerke")]),
    "dkb-visa": Case(lines(
        '"Karte";"Visa Kreditkarte 4930 •••• •••• 1234"', '""', '"Saldo vom 30.03.2025:";"-312,40 EUR"', '""',
        '"Belegdatum";"Wertstellung";"Status";"Beschreibung";"Umsatztyp";"Betrag";"Fremdwährungsbetrag"',
        '"12.03.25";"13.03.25";"Gebucht";"AMAZON MARKETPLACE";"Im Geschäft";"-29,99 €";""',
        '"15.03.25";"15.03.25";"Gebucht";"Ausgleich Kreditkarte gem. Abrechnung v. 28.02.25";"Lastschrift";"456,12 €";""',
        '"20.03.25";"21.03.25";"Vorgemerkt";"SPOTIFY";"Im Geschäft";"-10,99 €";""'),
        encoding="utf-8-sig", format="DKB Visa", accounts=[("card:dkb-visa:1234", "credit_card")],
        rows=[("2025-03-12", -2999, "AMAZON MARKETPLACE"), ("2025-03-15", 45612, "Ausgleich Kreditkarte")], pending=1),
    "dkb-visa-legacy": Case(lines(
        '"Kreditkarte:";"4930********1234 Kreditkarte";', '', '"Von:";"01.10.2022";', '"Bis:";"31.10.2022";',
        '"Saldo:";"-123.45 EUR";', '"Datum:";"31.10.2022";', '',
        '"Umsatz abgerechnet und nicht im Saldo enthalten";"Wertstellung";"Belegdatum";"Beschreibung";"Betrag (EUR)";'
        '"Ursprünglicher Betrag";',
        '"Ja";"05.10.2022";"04.10.2022";"SHELL TANKSTELLE";"-55,20";"";',
        '"Nein";"20.10.2022";"19.10.2022";"AMAZON.DE";"-19,99";"";'),
        format="DKB Visa (alt)", accounts=[("card:dkb-visa-legacy:1234", "credit_card")],
        rows=[("2022-10-04", -5520, "SHELL"), ("2022-10-19", -1999, "AMAZON.DE")]),
    "ing": Case(lines(
        "Umsatzanzeige;Datei erstellt am: 16.03.2025 10:00", "", "IBAN;DE41 5001 0517 0123 4567 89", "Kontoname;Girokonto",
        "Bank;ING", "Kunde;Max Mustermann", "Zeitraum;01.02.2025 - 15.03.2025", "Saldo;5.003,18;EUR", "",
        "Sortierung;Datum absteigend", "",
        "In der CSV-Datei finden Sie alle bereits gebuchten Umsätze. Die vorgemerkten Umsätze werden nicht aufgenommen, "
        "auch wenn sie in Ihrem Internetbanking angezeigt werden.", "",
        "Buchung;Wertstellungsdatum;Auftraggeber/Empfänger;Buchungstext;Verwendungszweck;Referenz;Saldo;Währung;Betrag;Währung",
        "14.03.2025;14.03.2025;REWE Markt GmbH;Lastschrift;REWE SAGT DANKE;NOTPROVIDED;5.003,18;EUR;-31,40;EUR",
        "01.03.2025;01.03.2025;Hausverwaltung Sonnenhof;Dauerauftrag / Terminüberweisung;Miete März;NOTPROVIDED;"
        "5.034,58;EUR;-950,00;EUR"),
        format="ING", accounts=[("DE41500105170123456789", "checking")],
        rows=[("2025-03-14", -3140, "REWE"), ("2025-03-01", -95000, "Hausverwaltung")]),
    "comdirect": Case(lines(
        ";", '"Umsätze Girokonto";"Zeitraum: 01.03.2025 - 31.03.2025";', '"Neuer Kontostand";"1.016,94 EUR";', "",
        '"Buchungstag";"Wertstellung (Valuta)";"Vorgang";"Buchungstext";"Umsatz in EUR";',
        '"offen";"--";"Lastschrift / Belastung";"Empfänger: Spotify AB Kto/IBAN: SE3550000000054910000003 BLZ/BIC: ESSESESS '
        'Buchungstext: Spotify Premium Ref. 123";"-10,99";',
        '"03.03.2025";"03.03.2025";"Übertrag / Überweisung";"Auftraggeber: Nordlicht Software GmbH Buchungstext: Gehalt März '
        'Ref. 456";"3.200,00";',
        '"02.03.2025";"02.03.2025";"Lastschrift / Belastung";"Empfänger: Stadtwerke Beispielstadt Kto/IBAN: '
        'DE02100100100006820101 BLZ/BIC: PBNKDEFFXXX Buchungstext: Abschlag Strom Ref. 789";"-78,00";',
        '"Alter Kontostand";"1.000,00 EUR";', "",
        '"Umsätze Visa-Karte (Kreditkarte)";"Zeitraum: 01.03.2025 - 31.03.2025";', '"Neuer Kontostand";"-41,98 EUR";', "",
        '"Buchungstag";"Umsatztag";"Vorgang";"Referenz";"Buchungstext";"Umsatz in EUR";',
        '"05.03.2025";"04.03.2025";"Visa-Umsatz";"12345";" AMAZON EU SARL ";"-29,99";',
        '"28.03.2025";"28.03.2025";"Visa-Kartenabrechnung";"67890";" SUMME MONATSABRECHNUNG VISA ";"456,12";',
        '"Alter Kontostand";"-468,11 EUR";'),
        format="comdirect + comdirect Visa",
        accounts=[("account:comdirect:girokonto", "checking"), ("card:comdirect-visa", "credit_card")],
        rows=[("2025-03-03", 320000, "Nordlicht Software GmbH"), ("2025-03-02", -7800, "Stadtwerke Beispielstadt"),
              ("2025-03-04", -2999, "AMAZON EU SARL"), ("2025-03-28", 45612, "SUMME MONATSABRECHNUNG VISA")], pending=1),
    "commerzbank-legacy": Case(lines(
        "Buchungstag;Wertstellung;Umsatzart;Buchungstext;Betrag;Währung;Auftraggeberkonto;Bankleitzahl Auftraggeberkonto;"
        "IBAN Auftraggeberkonto;Kategorie",
        "05.03.2025;05.03.2025;Lastschrift;Stadtwerke Beispielstadt Abschlag Strom End-to-End-Ref.: SWB-1 Mandatsref: "
        "SWB-778;-78,00;EUR;1234567;20040000;DE89200400000123456700;Haushalt"),
        encoding="utf-8", format="Commerzbank (alt)", accounts=[("DE89200400000123456700", "checking")],
        rows=[("2025-03-05", -7800, "Stadtwerke Beispielstadt")]),
    "commerzbank": Case(lines(
        "Buchungstag;Wertstellung;Umsatzart;Buchungstext;Betrag;Währung;IBAN Kontoinhaber;Kategorie;Sender;Empfänger;"
        "Verwendungszweck",
        "28.02.2025;28.02.2025;Überweisung;Gehalt;3200;EUR;DE89200400000123456700;Einnahmen;Nordlicht Software GmbH;"
        "Max Mustermann;Gehalt Februar",
        "01.03.2025;01.03.2025;Lastschrift;Miete;-950;EUR;DE89200400000123456700;Wohnen;Max Mustermann;"
        "Hausverwaltung Sonnenhof;Miete März"),
        encoding="utf-8-sig", format="Commerzbank", accounts=[("DE89200400000123456700", "checking")],
        rows=[("2025-02-28", 320000, "Nordlicht"), ("2025-03-01", -95000, "Hausverwaltung")]),
    "deutsche-bank": Case(lines(
        "Umsätze", "Konto;Filial-/Kontonummer;IBAN;Währung", "Girokonto;100 1234567 00;DE27100777770209299700;EUR", "",
        "1.3.2025 - 31.3.2025", "Letzter Kontostand;;;;2.123,8;EUR",
        "Vorgemerkte und noch nicht gebuchte Umsätze sind nicht Bestandteil dieser Übersicht.",
        "Buchungstag;Wert;Umsatzart;Begünstigter / Auftraggeber;Verwendungszweck;IBAN / Kontonummer;BIC;Kundenreferenz;"
        "Mandatsreferenz;Gläubiger ID;Fremde Gebühren;Betrag;Abweichender Empfänger;Anzahl der Aufträge;Anzahl der Schecks;"
        "Soll;Haben;Währung",
        "3.3.2025;3.3.2025;SEPA Lastschrift;Stadtwerke Beispielstadt;Abschlag Strom;DE02100100100006820101;PBNKDEFFXXX;;"
        "SWB-778;DE98ZZZ09999999999;;-78;;;;-78;;EUR",
        "28.3.2025;28.3.2025;SEPA Überweisung;Nordlicht Software GmbH;Gehalt März;DE75512108001245126199;;;;;;3.200;;;;;"
        "3.200;EUR",
        "Kontostand;31.3.2025;;;5.245,8;EUR"),
        encoding="utf-8-sig", format="Deutsche Bank / Postbank / norisbank",
        accounts=[("DE27100777770209299700", "checking")],
        rows=[("2025-03-03", -7800, "Stadtwerke"), ("2025-03-28", 320000, "Nordlicht")]),
    "deutsche-bank-legacy": Case(lines(
        "Umsätze Girokonto;Kundennummer: 1234567", "",
        "Buchungstag;Wert;Umsatzart;Begünstigter / Auftraggeber;Verwendungszweck;IBAN;BIC;Kundenreferenz;Mandatsreferenz ;"
        "Gläubiger ID;Fremde Gebühren;Betrag;Abweichender Empfänger;Abweichender Auftraggeber;Anzahl der Aufträge;"
        "Anzahl der Schecks;Soll;Haben;Währung",
        "05.02.2024;05.02.2024;Kartenzahlung;REWE Markt GmbH;REWE SAGT DANKE;;;;;;;;;;;;-31,40;;EUR",
        "06.02.2024;06.02.2024;SEPA Überweisung;Erika Mustermann;Danke;DE27100777770209299700;;;;;;;;;;;;45,00;EUR",
        "Kontostand;06.02.2024;;;1.013,60;EUR"),
        format="Deutsche Bank / Postbank / norisbank", accounts=[("account:deutsche-bank:girokonto", "checking")],
        rows=[("2024-02-05", -3140, "REWE"), ("2024-02-06", 4500, "Erika")]),
    "1822direkt": Case(lines(
        "Kontonummer;Datum/Zeit;Buchungstag;Wertstellung;Soll/Haben;Buchungsschlüssel;Buchungsart;Empfänger/Auftraggeber Name;"
        "Empfänger/Auftraggeber IBAN;Empfänger/Auftraggeber BIC;Glaeubiger-ID;Mandatsreferenz;Mandatsdatum;"
        + ";".join(f"Vwz.{index}" for index in range(18)) + ";End-to-End-Identifikation",
        "1234567890;25.03.2020 04:13;25.03.2020;25.03.2020;-19,99;005;Lastschrift;PayPal (Europe) S.a.r.l. et Cie., S.C.A.;"
        "LU89751000135104200E;PPLXLUL2;LU96ZZZ0000000000000000058;ABC123;01.01.2019;PP.1234.PP . Spot;ify AB, Ihr Ein;"
        "kauf bei Spotify" + ";" * 15 + ";NOTPROVIDED"),
        format="1822direkt", accounts=[("1234567890", "checking")], rows=[("2020-03-25", -1999, "PayPal")]),
    "n26": Case(lines(
        '"Booking Date","Value Date","Partner Name","Partner Iban",Type,"Payment Reference","Account Name","Amount (EUR)",'
        '"Original Amount","Original Currency","Exchange Rate"',
        '"2025-03-02","2025-03-02","REWE Markt GmbH","",Presentment,"-","Main Account",-23.45,"","",""',
        '"2025-03-01","2025-03-01","Nordlicht Software GmbH","DE75512108001245126199",Income,"Gehalt März","Main Account",'
        '3200.00,"","",""'),
        encoding="utf-8", format="N26", accounts=[("account:n26", "checking")],
        rows=[("2025-03-02", -2345, "REWE"), ("2025-03-01", 320000, "Nordlicht")]),
    "n26-legacy": Case(lines(
        '"Date","Payee","Account number","Transaction type","Payment reference","Category","Amount (EUR)",'
        '"Amount (Foreign Currency)","Type Foreign Currency","Exchange Rate"',
        '"2021-05-03","Spotify","","MasterCard Payment","","Media","-9.99","","",""'),
        encoding="utf-8", format="N26", accounts=[("account:n26-legacy", "checking")], rows=[("2021-05-03", -999, "Spotify")]),
    "n26-de": Case(lines(
        "Datum,Empfänger,Kontonummer,Transaktionstyp,Verwendungszweck,Kategorie,Betrag (EUR),Betrag (Fremdwährung),"
        "Fremdwährung,Wechselkurs",
        "2017-05-03,REWE Markt GmbH,,MasterCard Zahlung,,Lebensmittel,-12.5,,,"),
        encoding="utf-8", format="N26", accounts=[("account:n26-de", "checking")], rows=[("2017-05-03", -1250, "REWE")]),
    "revolut": Case(lines(
        "Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance",
        "CARD_PAYMENT,Current,2025-03-02 9:15:01,2025-03-03 6:11:59,Lidl,-12.50,0.00,EUR,COMPLETED,87.50",
        "TOPUP,Current,2025-03-01 10:00:00,2025-03-01 10:00:05,Top-Up by *1234,100.00,0.00,EUR,COMPLETED,100.00",
        "CARD_PAYMENT,Current,2025-03-04 12:00:00,,Rossmann,-5.20,0.00,EUR,PENDING,",
        "CARD_PAYMENT,Current,2025-03-04 12:30:00,2025-03-04 12:30:00,Google *temporary Hold,0.00,0.00,EUR,COMPLETED,87.50",
        "TRANSFER,Current,2025-03-05 08:00:00,2025-03-05 08:00:01,To Erika Mustermann,-20.00,0.50,EUR,COMPLETED,67.00"),
        encoding="utf-8", format="Revolut", accounts=[("account:revolut", "checking")],
        rows=[("2025-03-03", -1250, "Lidl"), ("2025-03-01", 10000, "Top-Up"), ("2025-03-05", -2050, "Erika Mustermann")],
        pending=1),
    "bunq": Case(lines(
        '"Date","Amount","Account","Counterparty","Name","Description"',
        '"2019-03-01","-8,78","NL12BUNQ2025123456","DE02100100100006820101","Stadtwerke Beispielstadt","Abschlag"',
        '"2019-03-02","750,00","NL12BUNQ2025123456","DE75512108001245126199","Nordlicht Software GmbH","Gehalt"'),
        encoding="utf-8", format="bunq", accounts=[("NL12BUNQ2025123456", "checking")],
        rows=[("2019-03-01", -878, "Stadtwerke"), ("2019-03-02", 75000, "Nordlicht")]),
    "bunq-nl": Case(lines(
        '"Datum","Bedrag","Rekening","Tegenrekening","Naam","Omschrijving"',
        '"2019-03-01","-8,78","NL12BUNQ2025123456","DE02100100100006820101","Stadtwerke Beispielstadt","Abschlag"'),
        encoding="utf-8", format="bunq", accounts=[("NL12BUNQ2025123456", "checking")],
        rows=[("2019-03-01", -878, "Stadtwerke")]),
    "tomorrow": Case(lines(
        "account_type,booking_date,valuta_date,sender_or_recipient,iban,booking_type,description,category,amount,currency",
        'Personal Account,2025-03-02,2025-03-02,REWE Markt GmbH,,Card Payment,Einkauf,Groceries,"-8,00",EUR'),
        encoding="utf-8", format="Tomorrow", accounts=[("account:tomorrow", "checking")], rows=[("2025-03-02", -800, "REWE")]),
    "trade-republic": Case(lines(
        "datetime,date,account_type,category,type,asset_class,name,symbol,shares,price,amount,fee,tax,currency,"
        "original_amount,original_currency,fx_rate,description,transaction_id,counterparty_name,counterparty_iban,"
        "payment_reference,mcc_code",
        '"2025-08-20T15:00:04.759491Z","2025-08-20","DEFAULT","CASH","CARD_TRANSACTION","","","","","","-53.060000","0.00",'
        '"0.00","EUR","","","","Card payment","tx1","Edeka","","","5411"',
        '"2025-08-21T10:00:00.000000Z","2025-08-21","DEFAULT","CASH","CARD_ORDER_FEE","","","","","","0.000000","-5.00",'
        '"0.00","EUR","","","","Card fee","tx2","","","",""'),
        encoding="utf-8", format="Trade Republic", accounts=[("account:trade-republic", "checking")],
        rows=[("2025-08-20", -5306, "Edeka"), ("2025-08-21", -500, "")]),
    "c24": Case(lines(
        "Transaktionstyp,Buchungsdatum,Karteneinsatz,Betrag,Zahlungsempfänger,IBAN,BIC,Verwendungszweck,Beschreibung,"
        "Kontonummer,Kontoname,Kategorie,Unterkategorie,Bargeldabhebung",
        'Online-Kartenzahlung,26.10.2026,26.10.2026 13:09,"-23,80 €",REWE Markt GmbH,,,Einkauf,,123456789,Hauptkonto,'
        "Lebensmittel,Supermarkt",
        'Überweisung,25.10.2026,,"1250,00 €",Nordlicht Software GmbH,DE75512108001245126199,,Gehalt,,123456789,Hauptkonto,'
        "Einkommen"),
        encoding="utf-8-sig", format="C24", accounts=[("account:c24", "checking")],
        rows=[("2026-10-26", -2380, "REWE"), ("2026-10-25", 125000, "Nordlicht")]),
    "amex": Case(lines(
        '"Datum","Beschreibung","Karteninhaber","Konto #","Betrag"',
        '"03/03/2025","NETFLIX.COM","MAX MUSTERMANN","-12345","13,99"',
        '"15/03/2025","ZAHLUNG ERHALTEN. BESTEN DANK.","MAX MUSTERMANN","-12345","-250,00"'),
        encoding="utf-8", format="American Express", accounts=[("card:amex", "credit_card")],
        rows=[("2025-03-03", -1399, "NETFLIX.COM"), ("2025-03-15", 25000, "ZAHLUNG ERHALTEN")]),
    "barclaycard": Case(lines(
        "Referenznummer;Buchungsdatum;Buchungsdatum;Betrag;Beschreibung;Typ;Status;Kartennummer;Originalbetrag;"
        "Mögliche Zahlpläne;Land;Karteninhaber;Kartennetzwerk;Kontaktlose Bezahlung;Details",
        "123;05.03.2025;06.03.2025;-29,99 €;AMAZON EU SARL;Belastung;Berechnet;4321 XXXX XXXX 9876;-29,99 €;;DE;"
        "Max Mustermann;Visa;Nein;AMAZON"),
        encoding="utf-8", format="Barclaycard", accounts=[("card:barclaycard:9876", "credit_card")],
        rows=[("2025-03-05", -2999, "AMAZON EU SARL")]),
    "paypal": Case(lines(
        PAYPAL_HEADER,
        paypal_row("09.05.2025", "Spotify AB", "Zahlung im Einzugsverfahren mit Zahlungsrechnung", "Abgeschlossen", "EUR",
                   "-10,99", "A1", "", "Soll"),
        paypal_row("09.05.2025", "", "Bankgutschrift auf PayPal-Konto", "Abgeschlossen", "EUR", "10,99", "A2", "A1", "Haben"),
        paypal_row("10.05.2025", "Steam", "Allgemeine Zahlung", "Abgeschlossen", "USD", "-20,00", "B1", "", "Soll"),
        paypal_row("10.05.2025", "", "Allgemeine Währungsumrechnung", "Abgeschlossen", "USD", "20,00", "B2", "B1", "Haben"),
        paypal_row("10.05.2025", "", "Allgemeine Währungsumrechnung", "Abgeschlossen", "EUR", "-18,40", "B3", "B1", "Soll"),
        paypal_row("11.05.2025", "Shop", "Allgemeine Autorisierung", "Abgeschlossen", "EUR", "-5,00", "C1", "", "Memo"),
        paypal_row("12.05.2025", "Shop", "Allgemeine Zahlung", "Ausstehend", "EUR", "-7,00", "D1", "", "Soll")),
        encoding="utf-8-sig", format="PayPal", accounts=[("wallet:paypal", "wallet")],
        rows=[("2025-05-09", -1099, "Spotify AB"), ("2025-05-09", 1099, "Spotify AB"), ("2025-05-10", -1840, "Steam")],
        pending=1),
    "vr-legacy": Case(lines(
        '"Volksbank eG";;;', '"Umsatzanzeige"', '"BLZ:";"12345678";;"Datum:";"04.04.2019"',
        '"Konto:";"1234567";;"Uhrzeit:";"10:00:00"', '"Abfrage von:";"Max Mustermann";;"Kontoinhaber:";"Max Mustermann"', '',
        '"Zeitraum:";;"von:";"28.03.2019";"bis:";', '"Betrag in EUR:";;"von:";" ";"bis:";" "',
        '"Sortiert nach:";"Buchungstag";"absteigend"', '',
        '"Buchungstag";"Valuta";"Auftraggeber/Zahlungsempfänger";"Empfänger/Zahlungspflichtiger";"Konto-Nr.";"IBAN";"BLZ";'
        '"BIC";"Vorgang/Verwendungszweck";"Kundenreferenz";"Währung";"Umsatz";" "',
        '"02.04.2019";"02.04.2019";"Max Mustermann";"REWE Markt GmbH";"";"DE02100100100006820101";"";"PBNKDEFFXXX";'
        '"Lastschrift\r\nREWE SAGT DANKE";"";"EUR";"23,45";"S"',
        '"01.04.2019";"01.04.2019";"Max Mustermann";"Nordlicht Software GmbH";"";"DE75512108001245126199";"";"";'
        '"Gutschrift\r\nGehalt April";"";"EUR";"3.200,00";"H"',
        ';;;;;;;;;"Anfangssaldo";"EUR";"22.257,11";"H"'),
        format="Volksbank (VR-Banking, alt)", accounts=[("account:vr-legacy", "checking")],
        rows=[("2019-04-02", -2345, "REWE"), ("2019-04-01", 320000, "Nordlicht")]),
}


@pytest.mark.parametrize("name", CASES)
def test_layout_parses(name):
    case = CASES[name]
    result = parse_csv(case.text.encode(case.encoding), case.file_name)
    assert result.format == case.format
    assert [(account.key, account.kind) for account in result.accounts] == case.accounts
    assert [(row.booking_date, row.amount_cents) for row in result.rows] == [(day, cents) for day, cents, _ in case.rows]
    for row, (_, _, payee) in zip(result.rows, case.rows):
        assert row.counterparty.startswith(payee), (row.counterparty, payee)
    assert result.pending == case.pending
    assert not result.skipped, result.skipped


def test_sparkasse_mt940_splits_sepa_tags():
    case = CASES["sparkasse-mt940"]
    netflix = parse_csv(case.text.encode(case.encoding)).rows[0]
    assert (netflix.purpose, netflix.creditor_id, netflix.mandate_ref) == ("Netflix Monatsabo", "NL07ZZZ000000000000", "NFX-123")


def test_1822direkt_joins_split_purpose():
    case = CASES["1822direkt"]
    assert parse_csv(case.text.encode(case.encoding)).rows[0].purpose == "PP.1234.PP . Spotify AB, Ihr Einkauf bei Spotify"


def test_card_sign_can_be_flipped_by_the_owner():
    case = CASES["amex"]
    flipped = parse_csv(case.text.encode(case.encoding), invert=False)
    assert [row.amount_cents for row in flipped.rows] == [1399, -25000]
    assert flipped.invertible and not flipped.inverted


def test_the_sign_switch_flips_only_the_card_section_of_a_combined_statement():
    case = CASES["comdirect"]
    content = case.text.encode(case.encoding)
    untouched = parse_csv(content)
    flipped = parse_csv(content, invert=True)
    assert [row.amount_cents for row in untouched.rows] == [320000, -7800, -2999, 45612]
    # The giro salary and bill stay as booked; the Visa purchase and the monthly settlement flip.
    assert [row.amount_cents for row in flipped.rows] == [320000, -7800, 2999, -45612]
    assert flipped.inverted
    assert [row.amount_cents for row in parse_csv(content, invert=False).rows] == [320000, -7800, -2999, 45612]


def test_an_export_of_several_accounts_keeps_each_booking_on_its_own_account():
    header = ("Bezeichnung Auftragskonto;IBAN Auftragskonto;BIC Auftragskonto;Bankname Auftragskonto;Buchungstag;"
              "Valutadatum;Name Zahlungsbeteiligter;IBAN Zahlungsbeteiligter;BIC (SWIFT-Code) Zahlungsbeteiligter;"
              "Buchungstext;Verwendungszweck;Betrag;Waehrung;Saldo nach Buchung;Bemerkung;Kategorie;Steuerrelevant;"
              "Glaeubiger ID;Mandatsreferenz")
    result = parse_csv(lines(
        header,
        "Girokonto;DE11430609671234567800;GENODEM1GLS;GLS Bank;03.03.2026;03.03.2026;REWE Markt GmbH;;;Lastschrift;"
        "Einkauf;-10,00;EUR;100,00;;;;;",
        "Tagesgeld;DE22430609671234567800;GENODEM1GLS;GLS Bank;02.03.2026;02.03.2026;GLS Bank;;;Gutschrift;"
        "Zinsen;5,00;EUR;500,00;;;;;").encode())
    assert [(row.account_iban, row.account_name) for row in result.rows] == [
        ("DE11430609671234567800", "Girokonto"), ("DE22430609671234567800", "Tagesgeld")]
    assert [(account.key, account.name) for account in result.accounts] == [
        ("DE11430609671234567800", "Girokonto"), ("DE22430609671234567800", "Tagesgeld")]


def test_atruvia_fingerprints_never_change():
    """Re-importing an export must find every booking again. This hash was taken from the parser
    the owner's data was imported with (2026-12-02); a change here duplicates their bookings."""
    rows = parse_csv(export(), "Umsaetze_DE02120300000000202051_2026.01.01.csv").rows
    assert len(rows) == 769
    assert hashlib.sha256("".join(row.fingerprint for row in rows).encode()).hexdigest()[:16] == "176a8e9167bb5021"
