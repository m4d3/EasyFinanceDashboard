# EasyFinanceDashboard

A private, offline dashboard for your bank account. Import the CSV export from online banking, and the app sorts the bookings into categories, finds recurring payments, and shows monthly and yearly overviews with charts. It runs as one portable Windows program. No account, no internet connection, no AI service is involved.

![Overview in dark mode: income, spending, cash flow per month and insights](docs/screenshots/01-overview.png)

More screenshots (1920 × 1080, dark mode, invented demo data): [charts](docs/screenshots/02-overview-charts.png), [transactions](docs/screenshots/03-transactions.png), [monthly](docs/screenshots/04-monthly.png), [yearly](docs/screenshots/05-yearly.png), [recurring payments](docs/screenshots/06-recurring.png), [categories and rules](docs/screenshots/07-categories-rules.png), [import](docs/screenshots/08-import.png), [import preview](docs/screenshots/09-import-preview.png), [settings](docs/screenshots/10-settings.png).

## Privacy

- The app runs a local server on `127.0.0.1` only. Other computers cannot reach it.
- A Content-Security-Policy allows the page to contact only that local server. The browser test asserts that no other host is ever requested.
- The server refuses requests whose `Host` is not a loopback name, and refuses writes from other web pages (`Origin` check).
- An imported CSV file is read once from the bytes you choose. The app never writes, moves or keeps the original file.
- Bookings, categories, rules, tags and notes are stored in one SQLite file in the app's data folder (see [Where the data lives](#where-the-data-lives)).

## Using the app

### Import

1. In online banking, open the account's transactions (Umsätze) and export them as CSV.
2. Open **Import** and drop one or more CSV files, or choose them with **Choose files**.
3. Check the preview: new bookings, bookings already imported, the time range, the detected format and the account.
4. If the file holds one account, adjust its **Account name** and **Kind** (Checking, Savings, Credit card, Wallet).
5. Select **Import N new bookings**.

Exports may overlap. A booking that is already stored is recognised by its date, amount, payee, purpose and balance, and is not added twice. Two identical bookings on the same day stay separate.

Pending bookings (vorgemerkt, offen, ausstehend, pending) are not imported, because banks change them when they book them. The preview counts them; a later export brings them in once booked. Card authorisation holds of 0.00 and balance or sum lines are skipped silently.

#### Supported exports

| Bank | Export |
| --- | --- |
| GLS Bank, Volksbanken, Raiffeisenbanken (Atruvia) | Current CSV, and the older VR-Banking CSV with an S/H column |
| Sparkassen | CSV-CAMT, CSV-MT940 (SEPA tags such as `SVWZ+` are split into purpose, creditor ID and mandate), credit card CSV |
| DKB | Current and older giro and Tagesgeld exports, current and older Visa exports |
| ING | Umsatzanzeige CSV |
| comdirect | Giro and Visa in one file; each section becomes its own account |
| Commerzbank | Current and older CSV |
| Deutsche Bank, Postbank, norisbank | Current and older CSV, including files with only Soll/Haben amounts |
| 1822direkt | CSV with the purpose split over `Vwz.0`–`Vwz.17` |
| N26, Revolut, bunq, Tomorrow, Trade Republic, C24 | Their CSV exports in German, English or Dutch; Revolut and Trade Republic fees are added to the amount |
| American Express, Barclaycard | Card CSV (Barclaycard offers Excel by default; save it as CSV) |
| PayPal | Activity report CSV (Aktivitätsbericht); see below |

Other banks work when their columns use common names for booking date, amount and payee. The file may be UTF-8, UTF-16 or Windows-1252 and may start with a preamble. A file without a booking date and an amount column is refused with a message that says what to export.

#### Accounts, cards and PayPal

Each import is assigned to an account: from the IBAN in the file, the card number's last four digits, or a name derived from the bank. **Accounts** on the Import page lists them; rename an account or change its kind there.

- **Debit cards** (girocard, Visa Debit, Mastercard Debit) need no extra import. Their bookings are already on the checking account.
- **Credit cards**: import the card's CSV as its own account. Until you do, the monthly settlement debit on the checking account counts as spending. Once both sides are imported, the settlement debit and the card's incoming payment are paired and put into **Card settlement**, which is excluded from totals. The card purchases count instead, so nothing is counted twice. A pair needs opposite amounts on two of your accounts, one of them a card or wallet, at most 10 days apart, and a settlement word (Kreditkarte, Abrechnung, Ausgleich, Visa, PayPal and similar) on one side.
- **PayPal** is a wallet account and works the same way: the bank debit for a PayPal payment pairs with PayPal's incoming bank transfer. Foreign-currency payments are imported once, with the euro amount PayPal charged and the shop's name. Memo rows and pending payments are skipped.
- Some card statements list purchases as positive amounts (American Express does). The app flips those signs. If the preview shows purchases as income, select **This statement lists purchases as positive amounts (flip the signs)**.

Removing a card import puts its settlement debit back into the totals.

**Imported files** lists every import. Removing an import deletes the bookings that file added, including your categories, tags and notes on them.

### Overview

Choose a period at the top right. Presets count back from the newest booking, so an older export still shows a full "12 months". The page shows:

- Income, spending, the amount saved and the savings rate, each compared with the previous period of the same length.
- Average spending per month, the latest account balance and the monthly fixed costs.
- **Cash flow**: income and spending per month, with the net as a line. Click a month to open it in the monthly overview.
- **Insights**: plain sentences about changes, the largest payment, price increases of subscriptions, new recurring payments and uncategorised bookings. Click one to see the bookings behind it.
- **Spending by category**, **Money flow** (income to category groups to savings), **Balance** over time and **Top payees**. Category and payee entries link to their bookings.

### Transactions

- Search with the search box or press `/`. Every word must match somewhere: payee, purpose, booking type, IBAN, tag, note or amount (`rewe 12,99`).
- Filter by date range, categories (including *Uncategorised*), tags, direction (in or out), amount range in euros, *Uncategorised* only and *Recurring* only. **Clear** removes all filters. The filter is part of the page address, so links from other pages open pre-filtered.
- The summary line shows the number of bookings and the money in, out and net for the current filter.
- Sort by **Date**, **Payee**, **Category** or **Amount** with the column headers; click the same header again to reverse the order. The first click on **Amount** puts the largest payments first, the second the largest incomes. The sort is part of the page address, like the filter. In a narrow window the date moves into the payee line and its header stays sortable.
- Click a category pill to change the category of one booking. When other bookings from the same payee have a different category, the message offers **Apply to all as rule**. Every change offers **Undo**.
- Select rows with their checkboxes; Shift+click selects a range. While rows are selected, the strip above the list sets a category, adds a tag or removes a tag for all of them. Choose *No category (use rules)* to hand bookings back to the rules.
- Click a row to open its details beside the list. In a window narrower than about 1180 pixels the details open as a panel over the dimmed list; click the dimmed area to close it. The details show all bank fields, category, tags, a private note, its recurring series, and **Show all bookings from this payee**. `Esc` closes the details and clears the selection.
- **Export CSV** saves all bookings with category, tags and note as a new semicolon-separated file. A text that starts with `=`, `+`, `-` or `@` gets a leading `'`, so a spreadsheet shows it instead of running it as a formula.

### Monthly overview

Step through months with the arrows or the month list. The page compares the month with the average of the six months before:

- Income, spending, saved amount and number of bookings.
- **Spending through the month**: the running total by day against the previous month and the six-month average.
- **Daily spending**: a calendar coloured by how much each day cost; the Less–More scale above it reads the colours in both themes. Click a day to list its bookings.
- **Categories against your average**: a bar for this month and a marker for the average.
- **Largest payments** and **Fixed costs this month**, paid or still expected.

### Yearly overview

Step through years with the arrows. The page shows the year's totals compared with the previous year, a month-by-month chart with last year's spending as a dashed line, a table of spending per category and month (coloured from less to more spent, with a scale above it; click a cell for its bookings), a treemap of the spending by category group, and a year-over-year table per category.

### Recurring payments

The app looks for bookings that repeat weekly, every two weeks, monthly, every two months, quarterly, half-yearly or yearly. It groups bookings by SEPA mandate (creditor ID and mandate reference) when the bank provides one, otherwise by payee and direction. Payments through a shared mandate, such as PayPal, are split by amount, so a monthly subscription paid through PayPal is still found.

- The summary shows fixed costs per month and per year, regular income, and what is left after fixed costs. Series in an excluded category (Card settlement, Internal transfer, Savings & investments) are listed but do not count, so a credit card bill does not count the card's subscriptions twice.
- Each payment shows its cadence, typical amount, price change (for example `+17.9%`), cost per year, next expected date and a trend line.
- **Confirm** marks a payment as recurring. **Ignore** removes it from the fixed costs; the button with the arrow counts it again. The list icon opens its bookings. Your choice stays with the payment's bookings, so it survives a price change or a new payment interval.
- **Coming up** lists payments expected in the 35 days after the newest booking.

A series counts as ended when no payment arrived for one and a half periods plus a week.

### Categories, rules and tags

- **Categories** have a name, a group (for example *Fixed costs*), a colour and an *Excluded* switch. Excluded categories, such as *Internal transfer* and *Savings & investments*, never count as income or spending. Click a name or group to rename it.
- **Rules** sort bookings automatically. A rule checks the payee, purpose, booking type, payee IBAN or any text, with *contains*, *is exactly*, *starts with* or a regular expression, optionally only for money in or out. It sets a category, adds tags, or both. Rules run from top to bottom; the first rule with a category wins, and the tags of every matching rule are added. New rules go to the top. While you type, the form shows how many bookings the rule matches.
- Your manual category always wins over rules. Transfers between two of your imported accounts go to *Internal transfer* automatically.
- **Tags** group bookings across categories, such as a holiday or a renovation. Rename a tag onto an existing tag to merge both.

The app starts with about 17 categories and 60 rules for common German payees (REWE, EDEKA, Miete, Gehalt, Stadtwerke, Netflix and others). All of them can be changed or deleted.

### Settings

- **Theme**: like Windows, light or dark.
- **Your data**: the number of bookings, the data folder and database file, **Export all bookings as CSV** and **Delete all data**. Deleting removes all bookings, categories, rules, tags and notes from the app and restores the starter set. Your CSV files are not touched.
- With more than one imported account, the sidebar shows an **Account** list that limits every page to one account.

### Where the data lives

- The packaged program keeps its data in the folder `FinanceDashboard-data` next to `FinanceDashboard.exe`. Copy both to move the app; copy the folder to back up. When that folder already holds `finance.sqlite3`, the app always uses it. Only a new folder that cannot be written (for example under `C:\Program Files`) makes the app use `%LOCALAPPDATA%\FinanceDashboard` instead. **Settings → Your data** shows which folder is in use.
- A source checkout keeps its data in `.data/` in the repository, which git ignores.
- Set the environment variable `FINANCE_DASHBOARD_DATA` to choose another folder.
- The window's browser profile and a startup log are in `%LOCALAPPDATA%\FinanceDashboard`.

## Windows executable

Run `npm run bootstrap` once, then `npm run bundle:windows`. This builds **dist/FinanceDashboard.exe**, one file that contains the Python server and the UI. Double-click it to open the app in its own window; closing the window stops the local server. The program needs the Microsoft Edge WebView2 Runtime, which Windows 11 includes. The executable is unsigned, so Windows SmartScreen may ask for confirmation on first start.

The build starts the program on a temporary loopback port and checks that it serves the page, its assets and the API schema. Run the program with `--smoke-test` to repeat that check, `--port 8130` for another port, or `--no-browser` for the server without a window.

The program listens on `127.0.0.1:8731` (set in [desktop.json](desktop.json)). The window stores your theme, periods and selected month per address, so a fixed port keeps them between starts. If another program already uses that port, the app starts on a free port instead, and those view settings start fresh for that session.

## Development

Use Python 3.13, Node.js 24 LTS and Git on PATH. From the repository root:

```powershell
npm run bootstrap
npm start
```

Open **http://127.0.0.1:8120**. For hot reload, run `npm run api` and `npm run dev` in separate terminals and open **http://127.0.0.1:5173**. To try the app without real data, write the synthetic export with `python -m backend.tests.sample_export sample.csv` and import that file. Every name and IBAN in it is invented.

For screenshots and demos, `python -m scripts.demo_database build/demo/FinanceDashboard-data --csv-dir build/demo/csv` builds a complete demo database: a giro account, a Visa card and a PayPal wallet from January 2025 to November 2026, imported through the real parser, with owner rules and tags. It refuses to overwrite an existing database. Start the app on it with the `FINANCE_DASHBOARD_DATA` environment variable set to that folder. The screenshots in `docs/screenshots/` were taken this way at 1920 × 1080 in dark mode.

| Area | Responsibility |
| --- | --- |
| [CSV import](backend/app/csv_import.py) | Encoding and delimiter detection, sections and preambles, pending rows, German amounts and dates, accounts, duplicate fingerprints. Pure functions. |
| [Bank profiles](backend/app/bank_profiles.py) | One entry per known export layout: its header signature, column names, account kind and quirks, with the source of each. Add a bank here, with a fixture in `backend/tests/test_bank_profiles.py`. |
| [Card settlement](backend/app/transfers.py) | Pairs a checking debit with the matching card or wallet payment. Pure functions. |
| [Recurring detection](backend/app/recurring.py) | Grouping by mandate or payee, amount clusters, cadence classification, price changes. Pure functions. |
| [Rules](backend/app/rules.py) | Rule matching and evaluation order. Pure functions. |
| [Store](backend/app/store.py) | SQLite schema, imports, edits, rule application, starter data from [defaults](backend/app/defaults.py). |
| [API](backend/app/main.py) | FastAPI routes, Pydantic [contracts](backend/app/models.py), privacy middleware, serving the built UI. |
| [Generated contract](contracts/openapi.json) | Exported OpenAPI document; Hey API generates the SDK in `frontend/src/api/generated/`. Regenerate both with `npm run generate` after an API change. |
| [Statistics](frontend/src/lib/stats.ts) | Totals, monthly flows, category sums, balance series and heat maps from cached bookings, plus [insights](frontend/src/lib/insights.ts) and [filters](frontend/src/lib/filters.ts). |
| [Pages](frontend/src/main.tsx) | Hash routes for Overview, Transactions, Monthly, Yearly, Recurring, Categories & rules, Import and Settings under `frontend/src/features/`. |
| [Design tokens](frontend/src/styles.css) | Light and dark palettes, chart series colours from a colour-vision-validated palette, layout. |

| Command | What it exercises |
| --- | --- |
| `npm run check:app` | pytest for parsing, recurring detection, rules and the API; contract and SDK drift; the UI's unit tests; type check and UI build. |
| `npm --prefix frontend test` | Only the UI's unit tests (Vitest): totals, periods, search and the monthly spending line, without a browser. |
| `npm run test:browser` | Builds the UI and drives it in Edge: imports the synthetic export, edits a category, visits every page, checks dark mode and a phone-width layout, and asserts the page contacted only its own server. Set `UI_SCREENSHOT_DIR` to save screenshots. Needs Microsoft Edge; run `python -m playwright install msedge` once if Playwright cannot find it. |

Continuous integration runs `npm run check:app` on Windows for every push and pull request ([workflow](.github/workflows/ci.yml)). See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

Python dependencies are pinned in `backend/requirements.txt`; refresh them with `uv pip compile --universal --python-version 3.13 --no-emit-index-url --no-annotate --no-header backend/requirements.in -o backend/requirements.txt`. Frontend resolution is pinned in `frontend/package-lock.json`.
