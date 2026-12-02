# Contributing

Thank you for helping. This project handles people's bank data, so two rules come first.

## Never share real bank data

- Do not attach real CSV exports, databases or screenshots of your own bookings to issues or pull requests.
- Test data is built in code: [backend/tests/sample_export.py](backend/tests/sample_export.py) writes a synthetic export, and [scripts/demo_database.py](scripts/demo_database.py) builds a demo database. Every name and IBAN in them is invented.
- To report a parsing problem with a bank's export, describe the header row and replace every value in one or two sample rows with invented ones (keep the format: date style, decimal comma, quoting).
- `.gitignore` excludes `*.csv`, `*.sqlite3` and the data folders, so an export lying in the checkout is not committed by accident.

## Keep the app offline

The app makes no network requests and runs on `127.0.0.1` only. Pull requests that add telemetry, online services, update checks or calls to AI services are not accepted. The browser test asserts that the page contacts only its own server.

## Set up and check

Use Python 3.13, Node.js 24 LTS and Git. From the repository root:

```powershell
npm run bootstrap
npm run check:app
```

`npm run check:app` runs the backend tests, checks the generated API contract and SDK for drift, runs the UI's unit tests, type-checks and builds the UI. CI runs the same command on Windows. `npm run test:browser` drives the built UI in Microsoft Edge; run it for changes to the UI.

After a change to the API models or routes, run `npm run generate` and commit `contracts/openapi.json` and `frontend/src/api/generated/` together with the change.

## Add a bank format

1. Add an entry to [backend/app/bank_profiles.py](backend/app/bank_profiles.py): header signature, column names, account kind and quirks, with the source of each.
2. Add a fixture with invented values to [backend/tests/test_bank_profiles.py](backend/tests/test_bank_profiles.py).
3. Add the bank to the "Supported exports" table in [docs/user-guide.md](docs/user-guide.md#supported-exports).

## Pull requests

- One concern per pull request, on a branch named `<type>/<short-slug>` (for example `feat/sparda-export`).
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `refactor:`, `perf:`, `test:`, `build:`, `chore:`.
- Update [docs/user-guide.md](docs/user-guide.md) in the same pull request when a user-visible control is added, renamed or changed.
- Add or update a test that checks the effect of the change.

## License of contributions

The project is licensed under the [GNU General Public License, version 3 or later](LICENSE). By opening a pull request, you agree that your contribution is licensed under the same terms.
