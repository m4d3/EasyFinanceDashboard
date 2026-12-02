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

The privacy model is described in the README's [Privacy](README.md#privacy) section: loopback only, a Content-Security-Policy, `Host` and `Origin` checks, and read-only imports.
