# User guide

How to use EasyFinanceDashboard, page by page. The [README](../README.md) has the short overview and the download.

## Import

1. In online banking, open the account's transactions (Umsätze) and export them as CSV.
2. Open **Import** and drop one or more CSV files, or choose them with **Choose files**.
3. Check the preview: new bookings, bookings already imported, the time range, the detected format and the account.
4. If the file holds one account, adjust its **Account name** and **Kind** (Checking, Savings, Credit card, Wallet).
5. Select **Import N new bookings**.

Exports may overlap. A booking that is already stored is recognised by its date, amount, payee, purpose and balance, and is not added twice. Two identical bookings on the same day stay separate.

Pending bookings (vorgemerkt, offen, ausstehend, pending) are not imported, because banks change them when they book them. The preview counts them; a later export brings them in once booked. Card authorisation holds of 0.00 and balance or sum lines are skipped silently.

### Supported exports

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

### Accounts, cards and PayPal

Each import is assigned to an account: from the IBAN in the file, the card number's last four digits, or a name derived from the bank. **Accounts** on the Import page lists them; rename an account or change its kind there.

- **Debit cards** (girocard, Visa Debit, Mastercard Debit) need no extra import. Their bookings are already on the checking account.
- **Credit cards**: import the card's CSV as its own account. Until you do, the monthly settlement debit on the checking account counts as spending. Once both sides are imported, the settlement debit and the card's incoming payment are paired and put into **Card settlement**, which is excluded from totals. The card purchases count instead, so nothing is counted twice. A pair needs opposite amounts on two of your accounts, one of them a card or wallet, at most 10 days apart, and a settlement word (Kreditkarte, Abrechnung, Ausgleich, Visa, PayPal and similar) on one side.
- **PayPal** is a wallet account and works the same way: the bank debit for a PayPal payment pairs with PayPal's incoming bank transfer. Foreign-currency payments are imported once, with the euro amount PayPal charged and the shop's name. Memo rows and pending payments are skipped.
- Some card statements list purchases as positive amounts (American Express does). The app flips those signs. If the preview shows purchases as income, select **This statement lists purchases as positive amounts (flip the card signs)**. The switch flips only card and wallet bookings. In a combined statement such as comdirect, the checking section keeps its signs.

Removing a card import puts its settlement debit back into the totals.

**Imported files** lists every import. Removing an import deletes the bookings that file added, including your categories, tags and notes on them.

## Overview

Choose a period at the top right. Presets count back from the newest booking, so an older export still shows a full "12 months". The page shows:

- Income, spending, the amount saved and the savings rate, each compared with the previous period of the same length.
- Average spending per month, the latest account balance and the monthly fixed costs.
- **Cash flow**: income and spending per month, with the net as a line. Click a month to open it in the monthly overview.
- **Insights**: plain sentences about changes, the largest payment, price increases of subscriptions, new recurring payments and uncategorised bookings. Click one to see the bookings behind it.
- Only bookings in euros count towards the totals, charts, insights and balance. If the period holds bookings in another currency, a note above the figures says how many are left out. They stay in the Transactions list with their own currency.
- **Spending by category**, **Money flow** (income to category groups to savings), **Balance** over time and **Top payees**. Category and payee entries link to their bookings.

## Transactions

- Search with the search box or press `/`. Every word must match somewhere: payee, purpose, booking type, IBAN, tag, note or amount (`rewe 12,99`).
- Filter by date range, categories (including *Uncategorised*), tags, direction (in or out), amount range in euros, *Uncategorised* only and *Recurring* only. **Clear** removes all filters. The filter is part of the page address, so links from other pages open pre-filtered.
- The summary line shows the number of bookings and the money in, out and net for the current filter. Like the Overview it counts euro bookings only and says how many bookings in another currency it left out.
- Sort by **Date**, **Payee**, **Category** or **Amount** with the column headers; click the same header again to reverse the order. The first click on **Amount** puts the largest payments first, the second the largest incomes. The sort is part of the page address, like the filter. In a narrow window the date moves into the payee line and its header stays sortable.
- Click a category pill to change the category of one booking. When other bookings from the same payee have a different category, the message offers **Apply to all as rule**. Every change offers **Undo**.
- Select rows with their checkboxes; Shift+click selects a range. While rows are selected, the strip above the list sets a category, adds a tag or removes a tag for all of them. Choose *No category (use rules)* to hand bookings back to the rules.
- Click a row to open its details beside the list. In a window narrower than about 1180 pixels the details open as a panel over the dimmed list; click the dimmed area to close it. The details show all bank fields, category, tags, a private note, its recurring series, and **Show all bookings from this payee**. `Esc` closes the details and clears the selection.
- **Export CSV** saves all bookings with category, tags and note as a new semicolon-separated file. A text that starts with `=`, `+`, `-` or `@` gets a leading `'`, so a spreadsheet shows it instead of running it as a formula.

## Monthly overview

Step through months with the arrows or the month list. The page compares the month with the average of the six months before:

- Income, spending, saved amount and number of bookings.
- **Spending through the month**: the running total by day against the previous month and the six-month average.
- **Daily spending**: a calendar coloured by how much each day cost; the Less–More scale above it reads the colours in both themes. Click a day to list its bookings.
- **Categories against your average**: a bar for this month and a marker for the average.
- **Largest payments** and **Fixed costs this month**, paid or still expected.
- **Where the money went**: a full-width treemap at the bottom with this month's spending by category group. Area is the share of the month's spending. A rectangle too small for its label hides the label.

## Yearly overview

Step through years with the arrows. The page shows the year's totals compared with the previous year, a month-by-month chart with last year's spending as a dashed line, a table of spending per category and month (coloured from less to more spent, with a scale above it; click a cell for its bookings), a treemap of the spending by category group (rectangles too small for their label hide it), and a year-over-year table per category.

## Recurring payments

The app looks for bookings that repeat weekly, every two weeks, monthly, every two months, quarterly, half-yearly or yearly. It groups bookings by SEPA mandate (creditor ID and mandate reference) when the bank provides one, otherwise by payee and direction. Payments through a shared mandate, such as PayPal, are split by amount, so a monthly subscription paid through PayPal is still found.

- The summary shows fixed costs per month and per year, regular income, and what is left after fixed costs. Series in an excluded category (Card settlement, Internal transfer, Savings & investments) are listed but do not count, so a credit card bill does not count the card's subscriptions twice.
- Each payment shows its cadence, typical amount, price change (for example `+17.9%`), cost per year, next expected date and a trend line.
- **Confirm** marks a payment as recurring. **Ignore** removes it from the fixed costs; the button with the arrow counts it again. The list icon opens its bookings. Your choice stays with the payment's bookings, so it survives a price change or a new payment interval.
- **Coming up** lists payments expected in the 35 days after the newest booking.

A series counts as ended when no payment arrived for one and a half periods plus a week.

## Categories, rules and tags

- **Categories** have a name, a group (for example *Fixed costs*), a colour and an *Excluded* switch. Excluded categories, such as *Internal transfer* and *Savings & investments*, never count as income or spending. Click a name or group to rename it.
- **Rules** sort bookings automatically. A rule checks the payee, purpose, booking type, payee IBAN or any text, with *contains*, *is exactly*, *starts with* or a regular expression, optionally only for money in or out. It sets a category, adds tags, or both. Rules run from top to bottom; the first rule with a category wins, and the tags of every matching rule are added. New rules go to the top. While you type, the form shows how many bookings the rule matches.
- A regular expression may take at most 0.5 seconds to check all your bookings. The app refuses to save a slower one and says how to simplify it. If a saved regular expression becomes too slow after a later import, the app skips that rule for every booking until you simplify it. All slow rules together add at most 2 seconds to each sorting run.
- Your manual category always wins over rules. Transfers between two of your imported accounts go to *Internal transfer* automatically, and a credit card bill paired with the card's own payment goes to *Card settlement*. Both stay assigned after you rename these categories. If you delete *Card settlement*, card bills go to *Internal transfer*; if you delete *Internal transfer*, transfers get no category. A new category with a deleted one's name does not take its place.
- **Tags** group bookings across categories, such as a holiday or a renovation. Rename a tag onto an existing tag to merge both.

The app starts with about 17 categories and 60 rules for common German payees (REWE, EDEKA, Miete, Gehalt, Stadtwerke, Netflix and others). All of them can be changed or deleted.

## Settings

- **Theme**: like Windows, light or dark.
- **Your data**: the number of bookings, the data folder and database file, **Change folder…**, **Export all bookings as CSV** and **Delete all data**. Deleting removes all bookings, categories, rules, tags and notes from the app and restores the starter set. Your CSV files are not touched.
- **Change folder…** opens a field for the full path of a new data folder; in the app's own window, **Browse…** picks one. **Move database here…** asks first, then copies the database there, checks the copy, continues on it and deletes the old file. A folder that already holds a database is never overwritten: **Use the database in that folder…** opens that one instead, and your current database stays where it is. A missing folder is created.
- With more than one imported account, the sidebar shows an **Account** list that limits every page to one account.

## Where the data lives

- The packaged program keeps its data in the folder `FinanceDashboard-data` next to `FinanceDashboard.exe`. Copy both to move the app; copy the folder to back up. When that folder already holds `finance.sqlite3`, the app always uses it. Only a new folder that cannot be written (for example under `C:\Program Files`) makes the app use `%LOCALAPPDATA%\FinanceDashboard` instead. **Settings → Your data** shows which folder is in use.
- A source checkout keeps its data in `.data/` in the repository, which git ignores.
- Choose another folder in **Settings → Your data → Change folder…**. The app saves that choice outside the data folder: in `%LOCALAPPDATA%\FinanceDashboard\location.json`, or in `.data-location.json` of a source checkout, which git ignores. If the chosen folder or its database is missing at start (an unplugged drive), the app opens the default folder instead and **Settings** says so; connect the drive and restart the app.
- The environment variable `FINANCE_DASHBOARD_DATA` beats both: it sets the folder, and **Settings** cannot change it while it is set.
- The window's browser profile and a startup log are in `%LOCALAPPDATA%\FinanceDashboard`.

## The Windows program

`FinanceDashboard.exe` is one file that contains the Python server and the UI. Double-click it to open the app in its own window; closing the window stops the local server. The program needs the Microsoft Edge WebView2 Runtime, which Windows 11 includes. The executable is unsigned, so Windows SmartScreen may ask for confirmation on first start.

Run the program with `--smoke-test` to check that it serves the page, its assets and the API schema, `--port 8130` for another port, or `--no-browser` for the server without a window. Without a window, open the link in `%LOCALAPPDATA%\FinanceDashboard\session-link.txt` in a browser; the program deletes that file when it stops.

The program listens on `127.0.0.1:8731` (set in [desktop.json](../desktop.json)). The window stores your theme, periods and selected month per address, so a fixed port keeps them between starts. If another program already uses that port, the app starts on a free port instead, and those view settings start fresh for that session.
