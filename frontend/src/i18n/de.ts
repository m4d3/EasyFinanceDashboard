import type { Messages } from "./en"
import { categories } from "./de/categories"
import { common } from "./de/common"
import { components } from "./de/components"
import { importPage } from "./de/import"
import { lib } from "./de/lib"
import { messages } from "./de/messages"
import { organize } from "./de/organize"
import { overview } from "./de/overview"
import { periods } from "./de/periods"
import { recurring } from "./de/recurring"
import { settings } from "./de/settings"
import { transactions } from "./de/transactions"

/** The German catalog. `satisfies` makes tsc fail on a missing key or a plural given as plain text. */
export const de = { ...categories, ...common, ...components, ...importPage, ...lib, ...messages, ...organize, ...overview, ...periods, ...recurring, ...settings, ...transactions } satisfies Messages

// `satisfies` does not flag an EXTRA key that arrives through a spread, so this does: a German key
// with no English one names itself in a "does not satisfy the constraint 'never'" error.
type NoneOf<Extra extends never> = Extra
export type GermanKeysWithoutEnglish = NoneOf<Exclude<keyof typeof de, keyof Messages>>
