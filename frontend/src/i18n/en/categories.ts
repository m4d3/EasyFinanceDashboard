import type { Section } from "../types"

/**
 * The starter categories and their groups, keyed by the seed_key and group_key the API sends
 * (CATEGORY_KEYS and GROUP_KEYS in backend/app/defaults.py). The UI shows these while a category
 * keeps its key; a name the owner edits is theirs and shows as stored. Keys start with "categories.".
 */
export const categories = {
  "categories.salary": "Salary",
  "categories.other_income": "Other income",
  "categories.rent_housing": "Rent & housing",
  "categories.utilities": "Utilities",
  "categories.insurance": "Insurance",
  "categories.phone_internet": "Phone & internet",
  "categories.subscriptions": "Subscriptions",
  "categories.groceries": "Groceries",
  "categories.drugstore_health": "Drugstore & health",
  "categories.transport": "Transport",
  "categories.dining_out": "Dining out",
  "categories.shopping": "Shopping",
  "categories.leisure_travel": "Leisure & travel",
  "categories.cash_withdrawal": "Cash withdrawal",
  "categories.fees_taxes": "Fees & taxes",
  "categories.savings_investments": "Savings & investments",
  "categories.internal_transfer": "Internal transfer",
  "categories.card_settlement": "Card settlement",
  "categories.group.income": "Income",
  "categories.group.fixed_costs": "Fixed costs",
  "categories.group.daily_life": "Daily life",
  "categories.group.lifestyle": "Lifestyle",
  "categories.group.other": "Other",
  "categories.group.transfers": "Transfers",
} satisfies Section
