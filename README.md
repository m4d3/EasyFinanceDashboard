# EasyFinanceDashboard

A private, offline dashboard for your bank accounts. Import the CSV export from online banking, and the app sorts your bookings into categories, finds recurring payments and shows monthly and yearly overviews. It is one portable Windows program: no account, no internet connection, no AI service.

![Overview: income, spending, cash flow per month and insights](docs/screenshots/01-overview.png)

## Screenshots

All screenshots show invented demo data.

| | |
| --- | --- |
| [![Spending by category, money flow, balance and top payees](docs/screenshots/02-overview-charts.png)](docs/screenshots/02-overview-charts.png) | [![Transactions with search, filters and categories](docs/screenshots/03-transactions.png)](docs/screenshots/03-transactions.png) |
| Overview: categories, money flow, balance | Transactions: search, filter, recategorise |
| [![Monthly overview with spending through the month and daily calendar](docs/screenshots/04-monthly.png)](docs/screenshots/04-monthly.png) | [![Treemap of the month's spending by category group](docs/screenshots/05-monthly-areas.png)](docs/screenshots/05-monthly-areas.png) |
| Monthly: against your six-month average | Monthly: where the money went |
| [![Yearly overview with month-by-month chart and category table](docs/screenshots/06-yearly.png)](docs/screenshots/06-yearly.png) | [![Yearly treemap and comparison with the previous year](docs/screenshots/07-yearly-areas.png)](docs/screenshots/07-yearly-areas.png) |
| Yearly: month by month, per category | Yearly: treemap and year-over-year |
| [![Recurring payments with cadence, price change and trend](docs/screenshots/08-recurring.png)](docs/screenshots/08-recurring.png) | [![Categories, rules and tags](docs/screenshots/09-categories-rules.png)](docs/screenshots/09-categories-rules.png) |
| Recurring payments and fixed costs | Categories, rules and tags |
| [![Import page with accounts and imported files](docs/screenshots/10-import.png)](docs/screenshots/10-import.png) | [![Import preview of a CSV file](docs/screenshots/13-import-preview.png)](docs/screenshots/13-import-preview.png) |
| Import: accounts and files | Import: preview before saving |
| [![Settings with theme, data folder and privacy](docs/screenshots/11-settings.png)](docs/screenshots/11-settings.png) | [![Overview in light mode](docs/screenshots/12-overview-light.png)](docs/screenshots/12-overview-light.png) |
| Settings: theme and data folder | Light mode |

## Features

- **Imports from more than 20 German banks and cards**: Sparkassen, Volksbanken, DKB, ING, comdirect, Commerzbank, Deutsche Bank, N26, Revolut, PayPal, American Express and more. Overlapping exports are merged without duplicates.
- **Categories, rules and tags**: about 60 starter rules for common German payees; your own rules match payee, purpose, IBAN or a regular expression.
- **Recurring payments**: subscriptions and fixed costs found by SEPA mandate or payee, with price changes and the next expected date.
- **Overviews**: cash flow, insights, money flow, balance, a daily spending calendar and treemaps per month and year.
- **Credit cards and PayPal**: card bills are paired with the card's own bookings, so nothing is counted twice.
- **Your data stays yours**: one SQLite file in a folder you choose; export everything as CSV at any time.

The [user guide](docs/user-guide.md) ([Deutsch](docs/user-guide.de.md)) describes every page and option.

## Privacy

- The app runs a local server on `127.0.0.1` only, and the page may contact nothing else.
- Each start creates a new secret, so other programs and other Windows users on the PC cannot read your data through the app.
- On Windows, the data folder is restricted to your account.
- Imported CSV files are read once and never changed, moved or kept.

Details: [user guide](docs/user-guide.md#where-the-data-lives) and [security policy](SECURITY.md).

## Install

1. Download `FinanceDashboard.exe` from [Releases](https://github.com/m4d3/EasyFinanceDashboard/releases).
2. Put it in a folder of its own, for example `Documents\Finance`.
3. Double-click it. The program is unsigned, so Windows SmartScreen may ask you to confirm the first start.

The app keeps its data in `FinanceDashboard-data` next to the program; copy that folder to back up. It needs the Microsoft Edge WebView2 Runtime, which Windows 11 includes.

## Build from source

With Python 3.13, Node.js 24 LTS and Git:

```powershell
npm run bootstrap
npm start                # open the link it prints
npm run check:app        # tests, type check and build
npm run bundle:windows   # builds dist/FinanceDashboard.exe
```

[Development](docs/development.md) covers the code map, the tests and the demo data. Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

## License

EasyFinanceDashboard is free software: you can redistribute it and modify it under the terms of the [GNU General Public License](LICENSE), version 3 or (at your option) any later version. It comes without any warranty. The program bundles third-party components under their own licenses; `THIRD_PARTY_NOTICES.txt` beside the exe lists them with their license texts.
