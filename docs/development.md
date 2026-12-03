# Development

How the code is organised and how to build, run and test it. The [README](../README.md) has the short version.

## Run from source

Use Python 3.13, Node.js 24 LTS and Git on PATH. From the repository root:

```powershell
npm run bootstrap
npm start
```

Open the link that `npm start` prints (`http://127.0.0.1:8120/api/session?token=…`). It sets the session cookie and opens the app; the plain address without the link shows the page but no data. The link changes with each start. For hot reload, run `npm run api` and `npm run dev` in separate terminals and open the link that `npm run api` prints (`http://127.0.0.1:5173/api/session?token=…`).

To try the app without real data, write the synthetic export with `python -m backend.tests.sample_export sample.csv` and import that file. Every name and IBAN in it is invented.

For screenshots and demos, `python -m scripts.demo_database build/demo/FinanceDashboard-data --csv-dir build/demo/csv` builds a complete demo database: a giro account, a Visa card and a PayPal wallet from January 2025 to November 2026, imported through the real parser, with owner rules and tags. It refuses to overwrite an existing database. Start the app on it with the `FINANCE_DASHBOARD_DATA` environment variable set to that folder. The screenshots in `docs/screenshots/` were taken this way at 1920 × 1080.

## Build the Windows program

Run `npm run bootstrap` once, then `npm run bundle:windows`. This builds **dist/FinanceDashboard.exe**. The build starts the program on a temporary loopback port and checks that it serves the page, its assets and the API schema, and that the API refuses requests without the session cookie. It then writes **dist/THIRD_PARTY_NOTICES.txt** with the license text of every bundled component (`python -m scripts.third_party_notices <file>`); ship it with every copy of the exe. [The Windows program](user-guide.md#the-windows-program) describes its options.

## Tests

| Command | What it exercises |
| --- | --- |
| `npm run check:app` | pytest for parsing, recurring detection, rules and the API; contract and SDK drift; the UI's unit tests; type check and UI build. CI runs this on Windows. |
| `npm --prefix frontend test` | Only the UI's unit tests (Vitest): totals, periods, search, charts and the monthly spending line, without a browser. |
| `npm run test:browser` | Builds the UI and drives it in Edge: opens the session link, imports the synthetic export, edits a category, moves the data folder, visits every page, checks dark mode and a phone-width layout, and asserts the page contacted only its own server. Set `UI_SCREENSHOT_DIR` to save screenshots. |

## Code map

| Area | Responsibility |
| --- | --- |
| [CSV import](../backend/app/csv_import.py) | Encoding and delimiter detection, sections and preambles, pending rows, German amounts and dates, accounts, duplicate fingerprints. Pure functions. |
| [Bank profiles](../backend/app/bank_profiles.py) | One entry per known export layout: its header signature, column names, account kind and quirks, with the source of each. Add a bank here, with a fixture in `backend/tests/test_bank_profiles.py`. |
| [Card settlement](../backend/app/transfers.py) | Pairs a checking debit with the matching card or wallet payment in the same currency. Pure functions. |
| [Recurring detection](../backend/app/recurring.py) | Grouping by mandate or payee, amount clusters, cadence classification, price changes. Pure functions. |
| [Rules](../backend/app/rules.py) | Rule matching, evaluation order and the time limit for regular expressions. |
| [Store](../backend/app/store.py) | SQLite schema and migrations, imports, edits, rule application, moving the database, starter data from [defaults](../backend/app/defaults.py). |
| [Data folder](../backend/app/paths.py) | Where the database lives, the saved folder choice, and the owner-only permissions on Windows: on the app's own folder, or on the database files alone in a folder the owner chose. |
| [Message codes](../backend/app/messages.py) | The code, English template and error classes of every message the API shows. See [Message codes](#message-codes). |
| [API](../backend/app/main.py) | FastAPI routes, Pydantic [contracts](../backend/app/models.py), privacy middleware and session cookie, serving the built UI. |
| [Generated contract](../contracts/openapi.json) | Exported OpenAPI document; Hey API generates the SDK in `frontend/src/api/generated/`. Regenerate both with `npm run generate` after an API change. |
| [Statistics](../frontend/src/lib/stats.ts) | Totals, monthly flows, category sums, balance series and heat maps from cached bookings, plus [insights](../frontend/src/lib/insights.ts) and [filters](../frontend/src/lib/filters.ts). |
| [Charts](../frontend/src/components/charts.ts) | ECharts options for every chart, including the treemaps. |
| [Pages](../frontend/src/main.tsx) | Hash routes for Overview, Transactions, Monthly, Yearly, Recurring, Categories & rules, Import and Settings under `frontend/src/features/`. |
| [Design tokens](../frontend/src/styles.css) | Light and dark palettes, chart series colours from a colour-vision-validated palette, layout. |

## Message codes

Every error the API returns and every skipped import line carries a stable machine code and its parameters, so the UI can show the message in the owner's language. An error body is `{detail, code, params}`; `detail` stays the English sentence for one release. A preview lists its examples twice: `skipped` (the English lines) and `skipped_details` (`{line, code, params}`, same order).

To add a message:

1. Add a member to `MessageCode` in [messages.py](../backend/app/messages.py) and its English template to `TEMPLATES`. The `{slots}` are the parameter names. A released code never changes meaning: add a new one.
2. Raise it with `NotFound`, `Conflict`, `Unprocessable` or `BadRequest` (all from `messages.py`), for example `raise NotFound(MessageCode.RULE_NOT_FOUND, rule_id=rule_id)`. Never build the English text yourself: the error renders it from the template. A skipped import line goes through `ParseResult.skip`.
3. Add a case to `CASES` in `backend/tests/test_i18n_message_codes.py` that triggers it through the API. That test also fails for a code without a template, without a case, or one no module raises.
4. Run `npm run generate`: the code list is the `MessageCode` type of the generated client.
5. Add the English and the German text, with the same `{slots}`, to `frontend/src/i18n/en/messages.ts` and `frontend/src/i18n/de/messages.ts` (key `"messages.<code>"`). `npx tsc --noEmit` in `frontend/` fails until both have it, because the catalog is typed against the generated code list. A message that is not an error (the data-folder notice in the info answer) travels as a code beside its English text in the same way; the UI shows it through `messageText` in `lib/messages.ts`.

Starter category names work the other way round: they are stored data, so the owner may rename them. Each starter category carries `seed_key` and its group `group_key` (the tables `CATEGORY_KEYS` and `GROUP_KEYS` in [defaults.py](../backend/app/defaults.py)), and the UI translates the name while the key is set. Editing the name clears `seed_key`, editing the group clears `group_key`, and a category the owner creates never has one. Rule patterns are matching text and are never translated. When you add a starter category, add its key to both tables; a test fails if one is missing.

## Dependencies

Python dependencies are pinned in `backend/requirements.txt`; refresh them with `uv pip compile --universal --python-version 3.13 --no-emit-index-url --no-annotate --no-header backend/requirements.in -o backend/requirements.txt`. Frontend resolution is pinned in `frontend/package-lock.json`.
