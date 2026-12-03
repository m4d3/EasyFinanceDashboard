# User guide

Deutsch: [Benutzerhandbuch](user-guide.de.md)

How to use EasyFinanceDashboard, page by page. The [README](../README.md) has the short overview and the download.

## Import

1. In online banking, open the account's transactions (Umsätze) and export them as CSV.
2. Open **Import** and drop one or more CSV or CAMT.053 files, or choose them with **Choose files**.
3. Check the preview: new bookings, bookings already imported, the time range, the detected format and the account.
4. If the file holds one account, adjust its **Account name** and **Kind** (Checking, Savings, Credit card, Wallet).
5. Select **Import N new bookings**. With several files, N counts a new booking that two of them hold once, as the import does.

Exports may overlap. A booking that is already stored is recognised by its account, date, amount, currency, payee, purpose and balance, and is not added twice. Two identical bookings on the same day stay separate, and so do two otherwise identical bookings in different currencies. Older versions stored the currency as the export wrote it (`€`, `eur`); the app now stores its three-letter code (`EUR`), so those bookings count as euros and are still recognised when their export comes again.

Pending bookings (vorgemerkt, offen, ausstehend, pending) are not imported, because banks change them when they book them. The preview counts them; a later export brings them in once booked. Card authorisation holds of 0.00 and balance or sum lines are skipped silently. A line the app cannot read, such as one with an invalid date, is skipped too; the preview says how many lines it skipped and quotes the first three.

A currency cell may hold a three-letter code such as `EUR` or `usd`, the word `Euro`, or the symbol `€` or `£`. An empty cell means euros. Any other cell skips its line, such as `$` or `¥`, which stand for several currencies, or a name such as `Dollar`. To import such a line, change the cell to the three-letter code in a copy of the export.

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

Other banks work when their columns use common names for booking date, amount and payee. The file may be UTF-8, UTF-16 or Windows-1252 and may start with a preamble. For a file whose columns the app does not recognise, you assign them yourself.

### CSV files the app does not recognise

If the app finds no booking date and amount column, the preview shows **Assign columns** instead of a sample.

1. For **Booking date** and **Amount**, choose the column that holds them. If the file has separate columns for money out and money in, choose them as **Debit** and **Credit** instead of **Amount**. Each column shows its first value in brackets.
2. Optionally choose **Payee**, **Purpose** and **Currency**. Choose **– not in the file –** to unassign a field.
3. Check the preview, which follows each choice. It counts new bookings and already imported ones, and it lists skipped lines with their reason, as for any other CSV.
4. Correct what the preview flags:
   - **Date order**: if some dates read both ways, such as `03/04/2025`, choose **Day first** or **Month first**. **As the dates show** picks the order that a day above 12 proves, and day first otherwise.
   - **The file writes money out as positive amounts**: tick it if expenses show as positive. The preview warns when every amount has the same sign.
   - **Currency of every booking**: without a currency column, every amount is read in this currency (three letters, `EUR` by default).
5. Select **Import N new bookings**.

Importing saves the assignment in the current database, under the file's column names. The next export with the same columns uses it at once, even if the bank changes the column order. If a column was renamed, added or removed, assign the columns again. Another database does not see the assignment, and **Delete all data** in Settings removes it. The original file is only read, never changed.

A file read through an assignment gets an account of its own per set of column names, unless the file names an IBAN. Two banks' exports are two accounts, and the next export with the same columns goes into the same one. The account is called *Bank CSV Girokonto* followed by four characters of its key (for example *Bank CSV Girokonto ••3fa9*). Rename it under **Accounts** on the Import page. A file whose first lines name a credit card (Kreditkarte, Visa, Mastercard) gets a card account per set of column names in the same way, such as *Bank CSV Kreditkarte ••8d4a*. Bookings imported by an earlier version sit in a shared account: *Bank CSV Girokonto*, *Bank CSV Kreditkarte*, or one named after a section line such as "Umsätze Tagesgeld" at the top of the file. Importing the same file again moves its bookings to the file's own account, with their notes, tags and categories. The new account keeps the statuses you chose for the shared account on the **Recurring payments** page. A saved view of the shared account then opens the new account. If the new account replaces the shared account -- all of its bookings move, into this one account -- it also keeps the name and kind you gave the shared account. If the shared account still holds other bookings, such as another bank's or a second card's, it stays with its name and statuses, and the new account gets the name its file gives it, so two accounts never share one name. The preview already shows the name and kind the new account will get.

### CAMT.053 statements

CAMT.053 is the XML account statement (ISO 20022) that German banks offer under the Deutsche Kreditwirtschaft specification. It has the same layout at every bank, so it needs no bank-specific support. Where online banking offers it, it is usually next to the CSV export or under the statements (Kontoauszüge) as "CAMT", "CAMT.053" or "XML"; some banks put one statement per day in a ZIP file, so unpack it and drop the `.xml` files.

- The app recognises a CAMT.053 file by its content, whatever its name. Versions camt.053.001.02 and later are read.
- Each statement names its account by IBAN. A batch booking, such as a collective transfer, becomes one booking per payment it lists.
- The payee is the creditor of a debit and the payer of a credit. A returned direct debit (Rücklastschrift) is money in, with the original creditor as payee.
- The purpose, mandate reference and creditor ID come from the statement. CAMT.053 carries no balance per booking and words some texts differently, so the same booking from a CSV export and from a CAMT.053 file is usually not recognised as one; import each account in one format.
- A file that declares a document type (`<!DOCTYPE`), XML that is not a CAMT.053 statement, and a damaged or cut-off file are refused with a message that says what to do. The app reads the file only; it never loads anything the file points to.

### Accounts, cards and PayPal

Each import is assigned to an account: from the IBAN in the file, the card number's last four digits, or a name derived from the bank. **Accounts** on the Import page lists them; rename an account or change its kind there.

A Barclaycard statement that lists several cards gives each card its own account. Earlier versions put all of them on the first card. Import such a statement again to move each card's bookings to its own account; their notes, tags and categories stay.

A C24 export gives the main account and each pocket an account of its own, named by its Kontoname and keyed by its Kontonummer. Earlier versions stored all C24 bookings in one account, and the stored bookings do not say which pocket they belong to. Import an export again to move the bookings it holds to their pocket, with their notes, tags and categories. Bookings that no export holds any more stay in the old combined C24 account; it disappears once it is empty.

- **Debit cards** (girocard, Visa Debit, Mastercard Debit) need no extra import. Their bookings are already on the checking account.
- **Credit cards**: import the card's CSV as its own account. Until you do, the monthly settlement debit on the checking account counts as spending. Once both sides are imported, the settlement debit and the card's incoming payment are paired and put into **Card settlement**, which is excluded from totals. The card purchases count instead, so nothing is counted twice. A pair needs opposite amounts on two of your accounts, one of them a card or wallet, at most 10 days apart, and a settlement word (Kreditkarte, Abrechnung, Ausgleich, Visa, PayPal and similar) on one side.
- **PayPal** is a wallet account and works the same way: the bank debit for a PayPal payment pairs with PayPal's incoming bank transfer. Foreign-currency payments are imported once, with the euro amount PayPal charged and the shop's name. Memo rows and pending payments are skipped.
- Some card statements list purchases as positive amounts (American Express does). The app flips those signs. If the preview shows purchases as income, select **This statement lists purchases as positive amounts (flip the card signs)**. The switch flips only card and wallet bookings. In a combined statement such as comdirect, the checking section keeps its signs.

Removing a card import puts its settlement debit back into the totals.

**Imported files** lists every import. Removing an import deletes the bookings that file added, including your categories, tags and notes on them.

## Overview

Choose a period at the top right. Presets count back from the newest booking, so an older export still shows a full "12 months". The page shows:

- Income, spending, the amount saved and the savings rate, each compared with the previous period of the same length. A preset compares by whole months; a custom range compares with the same number of days right before it. Refunds count against their category on every page: a refund lowers that category's spending and so the **Spending** total, and a category that took in more than it spent shows zero spending (the surplus counts as income). The categories always add up to **Spending**. Money in with no category is income, never a refund.
- Average spending per month over the months that have bookings (a month with income but no spending counts as zero), the latest account balance with its change over the period, and the monthly fixed costs. If an export does not settle a balance, it shows "–" instead of a guess. The same goes for the change when an account's first booking falls inside the period: its opening balance is not a change, so the card shows "–".
- **Cash flow**: income and spending per month, with the net as a line. Click a month to open it in the monthly overview.
- **Insights**: plain sentences about changes, the largest payment, price increases of subscriptions, new recurring payments and uncategorised bookings. Click one to see the bookings behind it.
- Only bookings in euros count towards the totals, charts, insights and balance. If the period holds bookings in another currency, a note above the figures says how many are left out. They stay in the Transactions list with their own currency.
- **Spending by category**, **Money flow** (income to category groups to savings), **Balance** over time and **Top payees**. Category and payee entries link to their bookings.
- **Statement check** (with one account chosen in the sidebar): compares your bank statement with the bookings. Opening balance plus every euro booking of the period, transfers and settlements included, is the computed balance; the card shows how far it is above or below the statement's closing balance, and a link opens those bookings. By default both balances are the ones the bank reported with a booking, and the card names the day. Where no booking carries a balance, or bookings of the same day do not show which came last, type the figure from your statement into **Opening balance on the statement** or **Closing balance on the statement**, as `1.360,00` or `1360`. Typed figures are never saved, and nothing in your files changes. A match does not prove that every booking is present.

## Transactions

- Search with the search box or press `/`. Every word must match somewhere: payee, purpose, booking type, IBAN, tag, note or amount (`rewe 12,99`).
- Filter by date range, categories (including *Uncategorised*), tags, direction (in or out), amount range in euros, currency (the **Currency** list appears when your bookings use more than one currency, or when a link has chosen one), *Uncategorised* only and *Recurring* only. **Clear** removes all filters. The filter is part of the page address, so links from other pages open pre-filtered.
- The summary line shows the number of bookings and the money in, out and net for the current filter. Like the Overview it counts euro bookings only and says how many bookings in another currency it left out.
- Sort by **Date**, **Payee**, **Category** or **Amount** with the column headers; click the same header again to reverse the order. The first click on **Amount** puts the largest payments first, the second the largest incomes. Sorting by **Category** puts a split booking by its parts: first by the category with the largest part, then by the next largest, so it sits after an unsplit booking of that first category. The sort is part of the page address, like the filter. In a narrow window the date moves into the payee line and its header stays sortable.
- Click a category pill to change the category of one booking. When other bookings from the same payee have a different category, the message offers **Apply to all as rule**. Every change offers **Undo**.
- Select rows with their checkboxes; Shift+click selects a range. While rows are selected, the strip above the list sets a category, adds a tag or removes a tag for all of them. Choose *No category (use rules)* to hand bookings back to the rules. A category change leaves split bookings as they are; the message counts them, for example "Groceries set for 2 bookings. 1 split booking kept its parts." Tags and notes reach split bookings too.
- **Split** in a booking's details allocates it to several categories, for example a €90.00 shopping receipt as €65.00 *Groceries* and €25.00 *Household*. Each part has a category and an amount in the booking's own currency. Type the amounts in the booking's direction (`65`, not `-65`, for a payment); a minus sign is money the other way, such as a deposit refunded on the same receipt. The line below the parts says how much is left to allocate. **Save split** stays off until there are at least two parts, each with a category, that add up to the booking exactly, to the cent; the app checks this again and keeps the previous split if not. A booking takes up to 20 parts. **Edit split** changes the parts, **Remove split** counts the booking under its own category again, and **Undo** in the message reverses either.
- A split booking stays one booking. The list shows it once with its whole amount and "Split into 2 categories" in place of a category, and the account's balance, the recurring payments and a new import of the same file see it once with its whole amount. Every category figure (Overview, Monthly and Yearly pages, treemaps, spending targets, the change from the previous month) counts each part in its own category; a part in an excluded category counts nowhere, like an excluded booking. Rules keep sorting the booking itself, but never change its parts. Filtering by a category finds a split booking with a part in it and shows below its amount how much of it is in the filtered categories, for example "−€25.00 of it in the filtered categories"; the summary line adds only that much. If you delete a part's category, that part becomes uncategorised and the parts still add up to the booking. Deleting the file's import deletes its split bookings with their parts.
- Click a row to open its details beside the list. In a window narrower than about 1180 pixels the details open as a panel over the dimmed list; click the dimmed area to close it. The details show all bank fields, category, tags, a private note, its recurring series, and **Show all bookings from this payee**. `Esc` closes the details and clears the selection.
- **Views** saves the filter, the sort, the account chosen in the sidebar and the dates under a name. Type a name, choose **Fixed dates** or **Rolling**, and click **Save view**. A fixed view keeps its dates. A rolling view covers the last 1 to 120 months up to the newest booking of its account, so it moves forward when you import a later month. Click a view's name to open it: it sets the filter, the sort and the sidebar account together. The pencil renames a view and the bin deletes it after a confirmation. Views are remembered in this app's window for the database that was open when you saved them, and another database does not show them. Each database carries an id of its own, so its views stay when you move the data folder. A database copied to another place keeps the same id and so shows the same views. Views saved by an earlier version are adopted once, under the folder the database sits in when you first open this version. A view stores category names. If a category, tag or account it names no longer exists, a message lists it, because the list may then show more than you saved.
- **Export these results** saves the bookings the list shows, with the current filter, the account chosen in the sidebar and the sort, in that order, with category, tags, note and each booking's own currency, as a new semicolon-separated file. The button is off while the list is empty. If a booking was deleted since the list loaded, nothing is saved; the message says how many of the selected bookings are gone, or that none exist any more, and the list reloads. To save every booking of every account, use **Export all bookings as CSV** in Settings. A text that starts with `=`, `+`, `-` or `@` gets a leading `'`, so a spreadsheet shows it instead of running it as a formula. Both exports write a split booking as one row per part: **Amount** and **Category** are the part's, and the last two columns, **Booking ID** and **Booking amount**, name the booking and its whole amount, so the parts of one booking add up to it again. When the list is filtered by category (including bookings without a category), **Export these results** writes only the parts that filter selects, so the **Amount** column adds up to the total the page shows; **Booking ID** and **Booking amount** stay. Without a category filter every part is written. Every other booking is one row whose **Booking amount** equals its **Amount**.

## Monthly overview

Step through months with the arrows or the month list. The page compares the month with the average of the six months before:

- Income, spending, saved amount and number of bookings.
- **Spending through the month**: the running total by day against the previous month and the six-month average.
- **Daily spending**: a calendar coloured by how much each day cost; the Less–More scale above it reads the colours in both themes. Click a day to list its bookings, each in the currency it was booked in; the colour counts euro bookings only.
- **Categories against your average**: a bar for this month and a marker for the average.
- **Largest payments** and **Fixed costs this month**, paid or still expected.
- **Change from the previous month**: each category's spending against the calendar month before, largest change first. A bar grows right of the middle line for more spending and left for less; the signed amount beside it says the same. A category spent in only one of the two months and uncategorised spending are listed too. The line above the bars gives the net increase or decrease over all categories. A month the import covers only in part shows its dates, for example "May 2026 (partial: 1 May – 14 May)". Each row has a button per month with that month's amount: it opens the Transactions page filtered to the bookings behind the figure (that month, the account chosen in the sidebar, currency EUR and the category). Like every total on the page, the figure counts euro bookings outside excluded categories (card settlement, own transfers, savings) only, so the list leaves out a booking in another currency; the rows add up to **Spending**. The first imported month, and a month after one without bookings, show "Comparison unavailable".
- **Spending targets**: a household target in euros for a category and month, compared with that category's spending over all accounts. Pick a category, enter the amount under **Target in €** and press **Set target**. Each target shows how much is left ("€70.00 left") or over ("€50.00 over"), the spent amount against the target, and the six-month average as a separate figure. **Edit** changes the amount (Esc cancels), **Remove** deletes the target, and **Undo** in the notice brings it back. A target of €0 is a real target; a month without one shows none. Each month keeps its own targets; they are saved in the database, survive a restart and a category rename, and go when their category is deleted. With one account chosen in the sidebar, the card asks you to choose **All accounts**, because a household target cannot be compared with one account's spending.
- **Where the money went**: a full-width treemap at the bottom with this month's spending by category group. Area is the share of the month's spending. A rectangle too small for its label hides the label. **View as table** shows the same figures as a table: each group's subtotal, marked "(group subtotal)", then its categories with the exact amount, the share of the period to one decimal (`0.1%`) and a button with the number of bookings that opens them on the Transactions page (euro bookings of the selected account scope in that period, payments out and their refunds; a category whose refunds exceed its payments shows "0 bookings" and no link). **View as chart** switches back; the choice holds for the yearly page too.

## Yearly overview

Step through years with the arrows. The page shows the year's totals compared with the previous year, a month-by-month chart with last year's spending as a dashed line, a table of spending per category and month (coloured from less to more spent, with a scale above it; click a cell for its bookings), a treemap of the spending by category group (rectangles too small for their label hide it; **View as table** lists its exact figures and bookings, as on the monthly page), and a year-over-year table per category.

## Recurring payments

The app looks for bookings that repeat weekly, every two weeks, monthly, every two months, quarterly, half-yearly or yearly. It groups bookings by SEPA mandate (creditor ID and mandate reference) when the bank provides one, otherwise by payee and direction. Bookings in different currencies never share a payment. Payments through a shared mandate, such as PayPal, are split by amount, so a monthly subscription paid through PayPal is still found.

- The summary shows fixed costs per month and per year, regular income, and what is left after fixed costs. Series in an excluded category (Card settlement, Internal transfer, Savings & investments) are listed but do not count, so a credit card bill does not count the card's subscriptions twice. Only payments in euros count; a note above the list says how many active payments in another currency are left out.
- Each payment shows its cadence, typical amount (in the currency of its bookings), price change (for example `+17.9%`), cost per year, next expected date and a trend line.
- **Confirm** marks a payment as recurring. **Ignore** removes it from the fixed costs; the button with the arrow counts it again. The list icon opens its bookings. Your choice stays with the payment's bookings, so it survives a price change or a new payment interval.
- With one account chosen in the sidebar, payments are detected among that account's bookings only: count, typical amount and interval describe that account, and Confirm and Ignore apply to that account's payment only. The All-accounts view and every other account keep their own choice, so when accounts disagree, All accounts shows the choice made in All accounts (Auto if none). A choice made earlier, before accounts were kept apart, still shows in All accounts.
- If the recurring payments cannot be loaded, the fixed costs show a dash with a **Retry** button instead of zero, and the other figures stay usable. If the account list cannot be loaded, the analysis pages show the error with **Retry** instead of figures that could belong to the wrong account.
- **Coming up** lists payments expected from the newest booking's day through the 35 days after it. A payment already past its expected date is not listed there; its row above says how many days overdue it is.
- **Account forecast** (labelled **Scheduled payments only**) appears when one account is chosen in the sidebar; with All accounts it asks you to choose one. It starts from the account's booked balance on its newest booking day and projects the 35 days after it as a dashed step line, using only that account's active, not ignored recurring payments in euros. A payment in an excluded category, such as a card settlement, still counts here because it still leaves this account. The list below the chart gives each day with expected payments and the balance at the end of that day; two payments on one day give one balance. The lowest expected balance and its date are named above the chart. Nothing else is predicted: bookings that are not recurring payments are not included, so the real balance will differ. If the account's balance is unknown on its newest day, the card lists the expected payments without any balance. Payments in another currency and payments already past their expected date are not projected; a note says how many.

A series counts as ended when no payment arrived for one and a half periods plus a week.

## Categories, rules and tags

- **Categories** have a name, a group (for example *Fixed costs*), a colour and an *Excluded* switch. Excluded categories, such as *Internal transfer* and *Savings & investments*, never count as income or spending. Click a name or group to rename it.
- **Rules** sort bookings automatically. A rule checks the payee, purpose, booking type, payee IBAN or any text, with *contains*, *is exactly*, *starts with* or a regular expression, optionally only for money in or out. It sets a category, adds tags, or both. Rules run from top to bottom; the first rule with a category wins, and the tags of every matching rule are added. New rules go to the top. While you type, the form shows how many bookings the rule matches.
- A regular expression may take at most 0.5 seconds to check all your bookings. The app refuses to save a slower one and says how to simplify it. If a saved regular expression becomes too slow after a later import, the app skips that rule for every booking until you simplify it. All slow rules together add at most 2 seconds to each sorting run.
- Your manual category always wins over rules. Transfers between two of your imported accounts go to *Internal transfer* automatically, and a credit card bill paired with the card's own payment goes to *Card settlement*. Both stay assigned after you rename these categories. If you delete *Card settlement*, card bills go to *Internal transfer*; if you delete *Internal transfer*, transfers get no category. A new category with a deleted one's name does not take its place.
- **Tags** group bookings across categories, such as a holiday or a renovation. Rename a tag onto an existing tag to merge both.

The app starts with about 17 categories and 60 rules for common German payees (REWE, EDEKA, Miete, Gehalt, Stadtwerke, Netflix and others). All of them can be changed or deleted. The starter categories and groups follow the **Language** setting, so *Groceries* reads *Lebensmittel* in Deutsch. The name and group fields on **Categories** show the stored English name. Once you rename a starter category or change its group, your text shows in every language.

## Settings

- **Theme**: like Windows, light or dark.
- **Language**: like Windows, English or Deutsch. *Like Windows* shows German on a German Windows and English on any other. Numbers and dates follow the choice: Deutsch writes `1.234,56 €`, English `€1,234.56`. The switch takes effect at once, without a restart. Every page, message and error follows it,, including the Settings notice that the previous data folder could not be opened. A reason that Windows gives inside a message, for example why a folder cannot be written, stays in the language of Windows. The starter categories and their groups show in the chosen language until you rename them (see [Categories, rules and tags](#categories-rules-and-tags)). Your own categories, tags, payees and imported texts stay as you or your bank wrote them.
- **Your data**: the number of bookings, the data folder and database file, **Change folder…**, **Export all bookings as CSV** and **Delete all data**. Deleting removes all bookings, categories, rules, tags and notes from the app and restores the starter set. Your CSV files are not touched.
- **Change folder…** opens a field for the full path of a new data folder; in the app's own window, **Browse…** picks one. **Move database here…** asks first, then copies the database there, checks the copy, continues on it and deletes the old file. A folder that already holds a database is never overwritten: **Use the database in that folder…** opens that one instead, and your current database stays where it is. It opens only a `finance.sqlite3` this app created, from any earlier version too; any other file of that name stays untouched, and the app keeps your current database. A missing folder is created.
- With more than one imported account, the sidebar shows an **Account** list that limits every page to one account.

## Where the data lives

- The packaged program keeps its data in the folder `FinanceDashboard-data` next to `FinanceDashboard.exe`. Copy both to move the app; copy the folder to back up. When that folder already holds `finance.sqlite3`, the app always uses it. Only a new folder that cannot be written (for example under `C:\Program Files`) makes the app use `%LOCALAPPDATA%\FinanceDashboard` instead. **Settings → Your data** shows which folder is in use.
- A source checkout keeps its data in `.data/` in the repository, which git ignores.
- Choose another folder in **Settings → Your data → Change folder…**. The app saves that choice outside the data folder: in `%LOCALAPPDATA%\FinanceDashboard\location.json`, or in `.data-location.json` of a source checkout, which git ignores. If the chosen folder or its database is missing at start (an unplugged drive), the app opens the default folder instead and **Settings** says so; connect the drive and restart the app.
- On Windows only your account, SYSTEM and the Administrators group may open the database. The app's own data folder is limited as a whole. In a folder you chose, only `finance.sqlite3` and the short-lived `finance.sqlite3-journal` that SQLite keeps beside it while the app saves a change are limited, and every other file there keeps its permissions.
- The environment variable `FINANCE_DASHBOARD_DATA` beats both: it sets the folder, and **Settings** cannot change it while it is set.
- The window's browser profile and a startup log are in `%LOCALAPPDATA%\FinanceDashboard`.

## The Windows program

`FinanceDashboard.exe` is one file that contains the Python server and the UI. Double-click it to open the app in its own window; closing the window stops the local server. The program needs the Microsoft Edge WebView2 Runtime, which Windows 11 includes. The executable is unsigned, so Windows SmartScreen may ask for confirmation on first start.

Run the program with `--smoke-test` to check that it serves the page, its assets and the API schema, `--port 8130` for another port, or `--no-browser` for the server without a window. Without a window, open the link in `%LOCALAPPDATA%\FinanceDashboard\session-link.txt` in a browser; the program deletes that file when it stops.

The program listens on `127.0.0.1:8731` (set in [desktop.json](../desktop.json)). The window stores your theme, periods and selected month per address, so a fixed port keeps them between starts. If another program already uses that port, the app starts on a free port instead, and those view settings start fresh for that session.
