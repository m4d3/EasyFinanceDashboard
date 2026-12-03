import type { Category } from "@/api/generated"
import { isMessageKey, t } from "@/i18n"

/** The catalog text of a seed key, or undefined for no key or one this UI does not know. */
function seedText(prefix: string, key: string | null | undefined) {
  const catalogKey = `${prefix}${key}`
  return key && isMessageKey(catalogKey) ? t(catalogKey) : undefined
}

/**
 * The name a category shows: a starter category in the current language while it keeps its
 * seed_key, otherwise the stored name. Renaming clears the key, so an owner's name always shows as
 * written. Forms that edit the name keep the stored one.
 */
export const categoryLabel = (category: Pick<Category, "name" | "seed_key">) =>
  seedText("categories.", category.seed_key) ?? category.name

/**
 * The label of each group, looked up by its stored name. A group still named as seeded shows in
 * the current language for every category filed under it: a category the owner adds to "Fixed
 * costs" carries no group_key, but sits in the same group as the starter ones that do.
 */
export function groupLabels(categories: Iterable<Pick<Category, "group" | "group_key">>): (group: string) => string {
  const keys = new Map<string, string>()
  for (const category of categories) if (category.group_key) keys.set(category.group, category.group_key)
  return group => seedText("categories.group.", keys.get(group)) ?? group
}
