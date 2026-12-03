# UI text catalog

Every word the UI shows lives here, in English and German.

## How to move a file's text into the catalog

`components/Sidebar.tsx` is the worked example.

1. List the file's text: `node tools/test_ui_text.js --list features/overview/Overview.tsx`.
2. Add one key per text to the English section file of the file's folder, for example
   `en/overview.ts`. A key starts with the section name (`"overview.title"`); `common.ts` holds
   only the app shell (sidebar, language control).
3. Add the same key to the German twin, `de/overview.ts`. Write concise UI German, formal "Sie",
   the words a German banking app uses (Buchung, Umsätze, Kategorie). `npx tsc --noEmit` in
   `frontend/` fails until both files have the same keys.
4. In the component, call `const t = useT()` (from `@/i18n`) and replace each text by
   `t("overview.title")`.
   - A value inside the text: `"Moved to {folder}."` and `t("settings.moved", { folder })`.
   - A count with a noun: `{ one: "{n} booking", other: "{n} bookings" }` and
     `t("overview.bookings", { n: count })`. Numbers come out in the user's format (`1.234`).
5. Run `node tools/test_ui_text.js --lower` and commit `tools/ui_text_baseline.json` with the
   file's lower count. Aim for 0.
6. A literal that is not language (a code, a sample path) can stay: put
   `// ui-text-ignore: <why>` on its line or the line above.

Each section file belongs to one folder, so parallel lanes never edit the same file. Do not add
keys to `en.ts`, `de.ts` or another folder's section.

## Glossary

One German word for each English term, in every section. Check a new German text against it.

| English | German | note |
|---|---|---|
| booking, transaction (in a sentence) | Buchung | |
| Transactions (the page) | Umsätze | also the bank's own word for the CSV export |
| payee, counterparty | Zahlungspartner | covers both directions; not "Empfänger" |
| category | Kategorie | |
| group (of categories) | Gruppe | |
| rule | Regel | |
| tag | Tag | plural "Tags" |
| note | Notiz | |
| recurring | wiederkehrend | "regular income" stays "regelmäßige Einnahmen" |
| cadence | Rhythmus | the values: wöchentlich, alle zwei Wochen, monatlich, ... |
| fixed costs | Fixkosten | |
| income | Einnahmen | not "Einkommen" |
| spending | Ausgaben | |
| net | Saldo | money in minus money out |
| refund | Erstattung | money back that lowers its category's spending |
| subtotal (of a group) | Zwischensumme | |
| spending target | Ausgabenziel | short "Ziel"; a household target covers all accounts ("Haushaltsziel") |
| left / over (a target) | übrig / darüber | |
| share (of a period's spending) | Anteil | |
| net increase / decrease (over all categories) | insgesamt mehr / weniger | not "Saldo", which is money in minus money out |
| balance | Kontostand | an account's balance; never "Saldo" |
| period | Zeitraum | |
| account | Konto | |
| account kinds: checking, savings, credit card, wallet | Girokonto, Sparkonto, Kreditkarte, Wallet | a wallet is PayPal and the like, not cash |
| transfer (between own accounts) | Umbuchung | |
| data folder | Datenordner | |
| view (a saved filter with sort, account and period) | Ansicht | rolling period: "gleitend" |
| column assignment, assign columns | Spaltenzuordnung, Spalten zuordnen | for a CSV layout the app does not recognise |
| debit, credit (columns of an export) | Soll, Haben | the bank's own words; never "Belastung", "Gutschrift" |
| split (a booking across categories), part | aufteilen, Aufteilung, Teil | "aufgeteilte Buchung"; never "Split" |

## Messages from the API and starter categories

- `messages.ts` holds the text of every message code the API sends with an error or a skipped
  import line. It is typed against the generated `MessageCode`, so `npx tsc --noEmit` fails until a
  new backend code has its English and German text. `lib/messages.ts` picks the text; a code the
  catalog lacks shows the English `detail` the API sent beside it.
- `categories.ts` holds the starter categories and groups, keyed by `seed_key` and `group_key`.
  `lib/categoryNames.ts` shows them while a category keeps its key; a renamed category shows its
  stored name.

## What is where

| file | holds |
|---|---|
| `en/<section>.ts` | the English text of one folder (or of `messages` and `categories`, below); the single source of its keys |
| `de/<section>.ts` | the German text; typed against the English file |
| `en.ts`, `de.ts` | merge the sections; `de.ts` fails tsc on a missing or extra German key |
| `index.ts` | `t()`, `useT()`, `formatMessage()` |
| `../lib/language.ts` | the language setting (System / English / Deutsch) and the number locale |
