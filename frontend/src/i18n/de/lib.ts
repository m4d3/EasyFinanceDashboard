import type { lib as en } from "../en/lib"

export const lib = {
  "lib.insight.kept.title": "Sie haben {share} Ihrer Einnahmen behalten",
  "lib.insight.kept.detail": "In diesem Zeitraum kamen {amount} mehr herein als hinausgingen.",
  "lib.insight.overspent.title": "Sie haben {amount} mehr ausgegeben als eingenommen",
  "lib.insight.overspent.detail": "Die größten Kategorien unten zeigen, woher die Differenz kommt.",
  "lib.insight.spendingUp.title": "Ausgaben {share} höher als im Vorzeitraum",
  "lib.insight.spendingDown.title": "Ausgaben {share} niedriger als im Vorzeitraum",
  "lib.insight.spending.detail": "Jetzt {now}, zuvor {before} (vom {from} bis {to}).",
  "lib.insight.jump.title": "{category} ist am stärksten gestiegen: +{amount}",
  "lib.insight.jump.detail": {
    one: "{amount} in diesem Zeitraum bei {n} Buchung.",
    other: "{amount} in diesem Zeitraum bei {n} Buchungen.",
  },
  "lib.insight.largest.title": "Größte Zahlung: {amount} an {payee}",
  "lib.insight.largest.detail": "{date} · {category}",
  "lib.insight.priceRise.title": "{name} ist um {percent} % teurer geworden",
  "lib.insight.priceRise.detail": "Jetzt {amount} {cadence}, {yearly} pro Jahr.",
  "lib.insight.newRecurring.title": {
    one: "{n} neue wiederkehrende Zahlung gestartet",
    other: "{n} neue wiederkehrende Zahlungen gestartet",
  },
  "lib.insight.newRecurring.item": "{name} ({amount} {cadence})",
  "lib.insight.frequent.title": {
    one: "Am häufigsten: {payee}, {n} Mal",
    other: "Am häufigsten: {payee}, {n} Mal",
  },
  "lib.insight.frequent.detail": "Insgesamt {total}, durchschnittlich {average}.",
  "lib.insight.open.title": {
    one: "{n} Buchung ohne Kategorie",
    other: "{n} Buchungen ohne Kategorie",
  },
  "lib.insight.open.detail": "Ordnen Sie sie einmal zu und legen Sie eine Regel an, damit künftige Importe sich selbst zuordnen.",

  "lib.currencyNotice": {
    one: "{n} Buchung in {currencies} ist in diesen Summen nicht enthalten.",
    other: "{n} Buchungen in {currencies} sind in diesen Summen nicht enthalten.",
  },

  "lib.kind.checking": "Girokonto",
  "lib.kind.savings": "Sparkonto",
  "lib.kind.credit_card": "Kreditkarte",
  "lib.kind.wallet": "Wallet",

  "lib.cadence.weekly": "wöchentlich",
  "lib.cadence.biweekly": "alle zwei Wochen",
  "lib.cadence.monthly": "monatlich",
  "lib.cadence.bimonthly": "alle zwei Monate",
  "lib.cadence.quarterly": "vierteljährlich",
  "lib.cadence.half-yearly": "halbjährlich",
  "lib.cadence.yearly": "jährlich",

  "lib.period.month": "Dieser Monat",
  "lib.period.last-month": "Letzter Monat",
  "lib.period.3m": "3 Monate",
  "lib.period.6m": "6 Monate",
  "lib.period.12m": "12 Monate",
  "lib.period.ytd": "Dieses Jahr",
  "lib.period.last-year": "Letztes Jahr",
  "lib.period.all": "Gesamter Zeitraum",

  "lib.category.uncategorised": "Ohne Kategorie",
  "lib.payee.unknown": "Unbekannt",

  "lib.error.input": "Eingabe",
  "lib.error.invalidValue": "ungültiger Wert",
  "lib.error.serverDown": "Der lokale App-Server antwortet nicht. Starten Sie Finance Dashboard neu.",
  "lib.error.requestFailed": "Die Anfrage ist fehlgeschlagen ({status}). Versuchen Sie es erneut; starten Sie die App neu, wenn der Fehler bleibt.",
} satisfies typeof en
