# Security policy

EasyFinanceDashboard stores bank bookings on the user's computer, so privacy problems are security problems.

## Reporting a vulnerability

Report vulnerabilities privately through GitHub's **Security → Report a vulnerability** form on this repository. Do not open a public issue for them, and do not include real bank data in the report.

Examples of what to report:

- The local server answers requests from another host or another web page.
- The page or the program contacts any server other than its own loopback address.
- An imported file is written, moved or kept.
- A crafted CSV file runs code, or an exported CSV runs a formula in a spreadsheet.

## Design

The privacy model:

- The server listens on `127.0.0.1` only and refuses a `Host` that is not a loopback name.
- A Content-Security-Policy lets the page contact only that server, and an `Origin` check refuses writes from other web pages.
- Each start creates a secret token; the API answers only requests that carry it as a session cookie (HTTP 401 otherwise), and its responses are never cached.
- On Windows, the data folder is restricted to the owner's account, SYSTEM and Administrators.
- Imported files are read once from the uploaded bytes and never written, moved or kept.

The code is in [backend/app/main.py](backend/app/main.py) and [backend/app/paths.py](backend/app/paths.py); the [README](README.md#privacy) has the short version.
