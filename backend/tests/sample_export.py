"""A synthetic bank export in the Atruvia (GLS Bank / Volksbank) CSV layout.

Every name and IBAN is invented. Tests, the browser check and anyone trying the
app without real data use it: `python -m backend.tests.sample_export out.csv`.
"""
from __future__ import annotations

import csv
from datetime import date, timedelta
import io
import random
import sys

HEADER = ("Bezeichnung Auftragskonto;IBAN Auftragskonto;BIC Auftragskonto;Bankname Auftragskonto;Buchungstag;"
          "Valutadatum;Name Zahlungsbeteiligter;IBAN Zahlungsbeteiligter;BIC (SWIFT-Code) Zahlungsbeteiligter;"
          "Buchungstext;Verwendungszweck;Betrag;Waehrung;Saldo nach Buchung;Bemerkung;Gekennzeichneter Umsatz;"
          "Glaeubiger ID;Mandatsreferenz").split(";")
ACCOUNT = ("Girokonto", "DE02120300000000202051", "GENODEM1GLS", "Beispielbank eG")
PAYPAL = ("PayPal Europe S.a.r.l. et Cie S.C.A", "LU89751000135104200E", "LU96ZZZ0000000000000000058", "PP-MANDATE-1")


def money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    euros, rest = divmod(abs(cents), 100)
    return f"{sign}{euros:,}".replace(",", ".") + f",{rest:02d}"


def bookings(start: date, end: date, seed: int = 7):
    """Yield (date, name, iban, booking text, purpose, cents, creditor id, mandate) in date order."""
    rng = random.Random(seed)
    day = start
    while day <= end:
        if day.day == 1:
            yield day, "Hausverwaltung Sonnenhof", "DE44500105175407324931", "Dauerauftrag", "Miete Wohnung 3 OG", -95000, "", ""
            yield day, "Sparplan Depot", "DE89370400440532013000", "Dauerauftrag", "Sparplan ETF", -20000, "", ""
        if day.day == 28:
            salary = 320000 + (15000 if day.month == 11 else 0)
            yield day, "Nordlicht Software GmbH", "DE75512108001245126199", "Lohn/Gehalt", f"Gehalt {day:%m/%Y}", salary, "", ""
        if day.day == 3:
            yield day, "Netflix International B.V.", "NL91ABNA0417164300", "Lastschrift", "Netflix Monatsabo", -1399, "NL07ZZZ000000000000", "NFX-123"
            yield day, PAYPAL[0], PAYPAL[1], "Lastschrift", "PayPal Spotify AB", -1099, PAYPAL[2], PAYPAL[3]
            # Electricity rises from 78 to 92 EUR in the second year.
            power = -7800 if day < start + timedelta(days=365) else -9200
            yield day, "Stadtwerke Beispielstadt", "DE12500105170648489890", "Lastschrift", "Abschlag Strom", power, "DE98ZZZ09999999999", "SWB-778"
        if day.day == 15:
            yield day, "Funkfunk Mobilfunk GmbH", "DE02100100100006820101", "Lastschrift", "Mobilfunk Rechnung", -2999, "DE11ZZZ00000000001", "FF-42"
            yield day, "FitWerk Studio", "DE02300209000106531065", "Lastschrift", "Mitgliedsbeitrag", -3490, "DE22ZZZ00000000002", "FW-9"
        if day.day == 10 and day.month in (1, 4, 7, 10):
            yield day, "Muster Versicherung AG", "DE02700100800030876808", "Lastschrift", "Hausratversicherung", -8750, "DE33ZZZ00000000003", "MV-1"
        if day.day == 20 and day.month == 3:
            yield day, "Muster Versicherung AG", "DE02700100800030876808", "Lastschrift", "Kfz-Versicherung", -42000, "DE33ZZZ00000000003", "MV-2"
        if rng.random() < 0.45:
            shop = rng.choice(["REWE Markt GmbH", "EDEKA Center", "ALDI SUED", "Lidl Dienstleistung", "Alnatura"])
            yield day, shop, "", "Kartenzahlung", f"{shop} Einkauf", -rng.randint(800, 9500), "", ""
        if rng.random() < 0.12:
            place = rng.choice(["Cafe Kranz", "Pizzeria Roma Restaurant", "Lieferando.de"])
            yield day, place, "", "Kartenzahlung", place, -rng.randint(900, 6500), "", ""
        if rng.random() < 0.06:
            yield day, "AMAZON PAYMENTS EUROPE", "", "Lastschrift", "Amazon Bestellung", -rng.randint(1200, 15000), "DE94ZZZ00000561653", f"AMZ-{rng.randint(1, 99999)}"
        if rng.random() < 0.05:
            yield day, PAYPAL[0], PAYPAL[1], "Lastschrift", "PayPal Kauf", -rng.randint(500, 8000), PAYPAL[2], PAYPAL[3]
        if rng.random() < 0.04:
            yield day, "DB Vertrieb GmbH", "", "Kartenzahlung", "DB Fahrkarte", -rng.randint(1500, 12000), "", ""
        if rng.random() < 0.03:
            yield day, "", "", "Bargeldauszahlung", "Geldautomat Hauptstr.", -rng.choice([5000, 10000, 20000]), "", ""
        if rng.random() < 0.02:
            yield day, "Erika Mustermann", "DE27100777770209299700", "Gutschrift", "Danke fuers Auslegen", rng.randint(1000, 6000), "", ""
        day += timedelta(days=1)


def export(start: date = date(2024, 1, 1), end: date = date(2025, 12, 31), seed: int = 7) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(HEADER)
    balance = 250000
    for day, name, iban, text, purpose, cents, creditor, mandate in bookings(start, end, seed):
        balance += cents
        writer.writerow([*ACCOUNT, f"{day:%d.%m.%Y}", f"{day:%d.%m.%Y}", name, iban, "", text, purpose,
                         money(cents), "EUR", money(balance), "", "", creditor, mandate])
    return buffer.getvalue().encode("utf-8")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "sample-export.csv"
    with open(target, "wb") as handle:
        handle.write(export())
    print(f"Wrote {target}")
