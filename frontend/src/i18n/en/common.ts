import type { Section } from "../types"

/** Text of the app shell: the sidebar and the language control. Keys outside a page's own section live here. */
export const common = {
  "app.name": "Finance Dashboard",
  "nav.label": "Main",
  "nav.overview": "Overview",
  "nav.transactions": "Transactions",
  "nav.monthly": "Monthly",
  "nav.yearly": "Yearly",
  "nav.recurring": "Recurring",
  "nav.manage": "Manage",
  "nav.organize": "Categories & rules",
  "nav.import": "Import",
  "nav.settings": "Settings",
  "nav.uncategorised": { one: "{n} booking without a category", other: "{n} bookings without a category" },
  "account.label": "Account",
  "account.all": "All accounts",
  "privacy.offline": "Offline. Your data never leaves this computer.",
  "language.label": "Language",
  "language.system": "Like Windows",
} satisfies Section
