"""Starter categories and rules so a first import is already sorted.

Keywords are the payee names and booking texts that appear in German bank
exports. Every entry is ordinary user data afterwards: rename, recolour or delete it.
"""

# Colours are the dataviz reference palette's eight categorical hues (light steps),
# repeated by group so neighbouring groups stay distinguishable.
BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = (
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
GREY = "#8a8f98"

# (name, group, colour, excluded from income/expense totals)
CATEGORIES = [
    ("Salary", "Income", GREEN, False),
    ("Other income", "Income", AQUA, False),
    ("Rent & housing", "Fixed costs", BLUE, False),
    ("Utilities", "Fixed costs", YELLOW, False),
    ("Insurance", "Fixed costs", VIOLET, False),
    ("Phone & internet", "Fixed costs", AQUA, False),
    ("Subscriptions", "Fixed costs", MAGENTA, False),
    ("Groceries", "Daily life", GREEN, False),
    ("Drugstore & health", "Daily life", RED, False),
    ("Transport", "Daily life", ORANGE, False),
    ("Dining out", "Lifestyle", ORANGE, False),
    ("Shopping", "Lifestyle", VIOLET, False),
    ("Leisure & travel", "Lifestyle", BLUE, False),
    ("Cash withdrawal", "Other", GREY, False),
    ("Fees & taxes", "Other", RED, False),
    ("Savings & investments", "Transfers", YELLOW, True),
    ("Internal transfer", "Transfers", GREY, True),
]
# Added in a later version, so existing databases receive it by migration (store._migrate).
CARD_SETTLEMENT_CATEGORY = ("Card settlement", "Transfers", GREY, True)
# The categories the app assigns itself, by a role that survives the owner renaming them.
INTERNAL_TRANSFER_ROLE = "internal_transfer"
CARD_SETTLEMENT_ROLE = "card_settlement"
ROLES = {"Internal transfer": INTERNAL_TRANSFER_ROLE, CARD_SETTLEMENT_CATEGORY[0]: CARD_SETTLEMENT_ROLE}

# Stable keys the UI translates the starter names and groups by (categories.seed_key / group_key).
# Written out, never derived from the English text: a key outlives any rewording of its name.
CATEGORY_KEYS = {
    "Salary": "salary", "Other income": "other_income", "Rent & housing": "rent_housing",
    "Utilities": "utilities", "Insurance": "insurance", "Phone & internet": "phone_internet",
    "Subscriptions": "subscriptions", "Groceries": "groceries", "Drugstore & health": "drugstore_health",
    "Transport": "transport", "Dining out": "dining_out", "Shopping": "shopping",
    "Leisure & travel": "leisure_travel", "Cash withdrawal": "cash_withdrawal", "Fees & taxes": "fees_taxes",
    "Savings & investments": "savings_investments", "Internal transfer": "internal_transfer",
    "Card settlement": "card_settlement",
}
GROUP_KEYS = {"Income": "income", "Fixed costs": "fixed_costs", "Daily life": "daily_life",
              "Lifestyle": "lifestyle", "Other": "other", "Transfers": "transfers"}

# (category, field, pattern, direction); patterns are case-insensitive substrings.
RULES = [
    ("Salary", "any", "gehalt", "in"),
    ("Salary", "any", "lohn", "in"),
    ("Salary", "booking_text", "lohn/gehalt", "in"),
    ("Rent & housing", "any", "miete", "out"),
    ("Rent & housing", "any", "hausgeld", "out"),
    ("Utilities", "any", "stadtwerke", "out"),
    ("Utilities", "any", "strom", "out"),
    ("Utilities", "any", "rundfunk", "out"),
    ("Utilities", "any", "vattenfall", "out"),
    ("Utilities", "any", "e.on", "out"),
    ("Insurance", "any", "versicherung", "out"),
    ("Insurance", "any", "allianz", "out"),
    ("Insurance", "any", "huk-coburg", "out"),
    ("Insurance", "any", "krankenkasse", "out"),
    ("Phone & internet", "any", "telekom", "out"),
    ("Phone & internet", "any", "vodafone", "out"),
    ("Phone & internet", "any", "o2 ", "out"),
    ("Phone & internet", "any", "1&1", "out"),
    ("Subscriptions", "any", "netflix", "out"),
    ("Subscriptions", "any", "spotify", "out"),
    ("Subscriptions", "any", "disney plus", "out"),
    ("Subscriptions", "any", "apple.com", "out"),
    ("Subscriptions", "any", "audible", "out"),
    ("Groceries", "counterparty", "rewe", "out"),
    ("Groceries", "counterparty", "edeka", "out"),
    ("Groceries", "counterparty", "aldi", "out"),
    ("Groceries", "counterparty", "lidl", "out"),
    ("Groceries", "counterparty", "kaufland", "out"),
    ("Groceries", "counterparty", "netto", "out"),
    ("Groceries", "counterparty", "penny", "out"),
    ("Groceries", "counterparty", "alnatura", "out"),
    ("Groceries", "counterparty", "denns", "out"),
    ("Drugstore & health", "counterparty", "dm-drogerie", "out"),
    ("Drugstore & health", "counterparty", "dm drogerie", "out"),
    ("Drugstore & health", "counterparty", "rossmann", "out"),
    ("Drugstore & health", "counterparty", "apotheke", "out"),
    ("Transport", "any", "db vertrieb", "out"),
    ("Transport", "any", "deutsche bahn", "out"),
    ("Transport", "any", "deutschlandticket", "out"),
    ("Transport", "counterparty", "aral", "out"),
    ("Transport", "counterparty", "shell", "out"),
    ("Transport", "counterparty", "esso", "out"),
    ("Transport", "counterparty", "jet tankstelle", "out"),
    ("Dining out", "any", "restaurant", "out"),
    ("Dining out", "any", "lieferando", "out"),
    ("Dining out", "any", "mcdonalds", "out"),
    ("Dining out", "any", "cafe", "out"),
    ("Shopping", "any", "amazon", "out"),
    ("Shopping", "any", "zalando", "out"),
    ("Shopping", "any", "ikea", "out"),
    ("Leisure & travel", "any", "booking.com", "out"),
    ("Leisure & travel", "any", "airbnb", "out"),
    ("Leisure & travel", "any", "kino", "out"),
    ("Cash withdrawal", "booking_text", "bargeldauszahlung", "out"),
    ("Cash withdrawal", "any", "geldautomat", "out"),
    ("Fees & taxes", "booking_text", "abschluss", "any"),
    ("Fees & taxes", "any", "entgelt", "out"),
    ("Fees & taxes", "any", "finanzamt", "any"),
    ("Savings & investments", "any", "sparplan", "out"),
    ("Savings & investments", "any", "depot", "out"),
]
