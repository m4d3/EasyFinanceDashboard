import { categories } from "./en/categories"
import { common } from "./en/common"
import { components } from "./en/components"
import { importPage } from "./en/import"
import { lib } from "./en/lib"
import { messages } from "./en/messages"
import { organize } from "./en/organize"
import { overview } from "./en/overview"
import { periods } from "./en/periods"
import { recurring } from "./en/recurring"
import { settings } from "./en/settings"
import { transactions } from "./en/transactions"

/** The English catalog: the single source of every key. One section file per area, so lanes never share a file. */
export const en = { ...categories, ...common, ...components, ...importPage, ...lib, ...messages, ...organize, ...overview, ...periods, ...recurring, ...settings, ...transactions }
/** The sections in the order merged above; i18n.test.ts checks that no two of them share a key. */
export const englishSections = { categories, common, components, import: importPage, lib, messages, organize, overview, periods, recurring, settings, transactions }

export type Messages = typeof en
