import { useEffect, useRef } from "react"
import { ChevronDown, FilterX, Search } from "lucide-react"
import type { Category } from "@/api/generated"
import { Picker, type PickerOption } from "@/components/Picker"
import { Segmented } from "@/components/ui"
import { t, useT } from "@/i18n"
import { categoryLabel, groupLabels } from "@/lib/categoryNames"
import type { TxSearch } from "@/lib/filters"
import { UNCATEGORISED } from "@/lib/stats"

// `t`, not `useT`: these run inside a component's render, which already re-renders on a language change.
export function categoryOptions(categories: Category[], withNone = false): PickerOption[] {
  const groupLabel = groupLabels(categories)
  // Sorted by what the picker shows, so a group's categories stay under one header in either language.
  const options = categories.map(category => ({ value: String(category.id), label: categoryLabel(category), color: category.color, group: groupLabel(category.group) }))
    .sort((a, b) => a.group.localeCompare(b.group) || a.label.localeCompare(b.label))
  return [
    ...(withNone ? [{ value: String(UNCATEGORISED), label: t("transactions.uncategorised"), color: "#8a8f98", group: t("transactions.group.none") }] : []),
    ...options,
  ]
}

const NO_CATEGORY = "none"

/** Category choices for editing bookings, led by "No category", which hands them back to the rules. */
export const editOptions = (categories: Category[]): PickerOption[] =>
  [{ value: NO_CATEGORY, label: t("transactions.noCategory"), group: t("transactions.group.reset") }, ...categoryOptions(categories)]

/** The category an `editOptions` value stands for; null means "use the rules". */
export const chosenCategory = (value: string) => value === NO_CATEGORY ? null : Number(value)

const toggle = <T,>(list: T[] | undefined, value: T) => {
  const next = list?.includes(value) ? list.filter(item => item !== value) : [...(list ?? []), value]
  return next.length ? next : undefined
}

interface Props {
  search: TxSearch
  update: (change: Partial<TxSearch>) => void
  categories: Category[]
  tags: string[]
  /** Currency codes the shown account's bookings use. */
  currencies: string[]
  earliest: string
  latest: string
}

export function FilterBar({ search, update, categories, tags, currencies, earliest, latest }: Props) {
  const t = useT()
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    // "/" jumps to the search box from anywhere on the page, as in most list apps.
    const focus = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement
      if (event.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) {
        event.preventDefault()
        input.current?.focus()
      }
    }
    window.addEventListener("keydown", focus)
    return () => window.removeEventListener("keydown", focus)
  }, [])

  const chosenCategories = (search.categories ?? []).map(String)
  const categoryLabel = chosenCategories.length === 1
    ? categoryOptions(categories, true).find(option => option.value === chosenCategories[0])?.label ?? t("transactions.filter.categoryFallback")
    : chosenCategories.length ? t("transactions.filter.categoriesChosen", { n: chosenCategories.length }) : t("transactions.filter.allCategories")

  return <div className="filters">
    <label className="search">
      <Search size={16}/>
      <input ref={input} className="input" type="search" placeholder={t("transactions.filter.searchPlaceholder")} aria-label={t("transactions.filter.searchLabel")}
        value={search.q ?? ""} onChange={event => update({ q: event.target.value || undefined })}/>
      {!search.q && <kbd>/</kbd>}
    </label>
    <input className="input" type="date" aria-label={t("transactions.filter.from")} min={earliest} max={latest} value={search.from ?? ""}
      onChange={event => update({ from: event.target.value || undefined })}/>
    <input className="input" type="date" aria-label={t("transactions.filter.to")} min={earliest} max={latest} value={search.to ?? ""}
      onChange={event => update({ to: event.target.value || undefined })}/>
    <Picker multiple options={categoryOptions(categories, true)} selected={chosenCategories} placeholder={t("transactions.filter.categoriesPlaceholder")}
      onSelect={value => update({ categories: toggle(search.categories, Number(value)) })}
      trigger={props => <button type="button" className="btn" {...props}>{categoryLabel}<ChevronDown size={14}/></button>}/>
    <Picker multiple options={tags.map(tag => ({ value: tag, label: tag }))} selected={search.tags ?? []} placeholder={t("transactions.filter.tagsPlaceholder")}
      onSelect={value => update({ tags: toggle(search.tags, value) })}
      trigger={props => <button type="button" className="btn" disabled={!tags.length} {...props}>
        {search.tags?.length ? t("transactions.filter.tagsChosen", { tags: search.tags.join(", ") }) : t("transactions.filter.allTags")}<ChevronDown size={14}/></button>}/>
    <Segmented label={t("transactions.filter.direction")} value={search.direction ?? "all"} onChange={value => update({ direction: value === "all" ? undefined : value })}
      options={[["all", t("transactions.filter.all")], ["out", t("transactions.out")], ["in", t("transactions.in")]] as const}/>
    <input className="input" type="number" min={0} step="0.01" style={{ width: 110 }} placeholder={t("transactions.filter.min")} aria-label={t("transactions.filter.minLabel")}
      value={search.min ?? ""} onChange={event => update({ min: event.target.value === "" ? undefined : Number(event.target.value) })}/>
    <input className="input" type="number" min={0} step="0.01" style={{ width: 110 }} placeholder={t("transactions.filter.max")} aria-label={t("transactions.filter.maxLabel")}
      value={search.max ?? ""} onChange={event => update({ max: event.target.value === "" ? undefined : Number(event.target.value) })}/>
    {/* One currency in the data: nothing to choose, unless a link already chose one (it must stay visible and clearable). */}
    {(currencies.length > 1 || search.currency) && <select className="select" aria-label={t("transactions.filter.currency")} value={search.currency ?? ""}
      onChange={event => update({ currency: event.target.value || undefined })}>
      <option value="">{t("transactions.filter.allCurrencies")}</option>
      {[...new Set([...currencies, ...(search.currency ? [search.currency] : [])])].sort().map(code => <option key={code} value={code}>{code}</option>)}
    </select>}
    <label className="check"><input type="checkbox" checked={Boolean(search.uncategorised)}
      onChange={event => update({ uncategorised: event.target.checked || undefined })}/>{t("transactions.uncategorised")}</label>
    <label className="check"><input type="checkbox" checked={Boolean(search.recurring)}
      onChange={event => update({ recurring: event.target.checked ? "any" : undefined })}/>{t("transactions.filter.recurring")}</label>
    <button type="button" className="btn ghost" onClick={() => update({ q: undefined, from: undefined, to: undefined, categories: undefined,
      tags: undefined, direction: undefined, min: undefined, max: undefined, uncategorised: undefined, currency: undefined, recurring: undefined })}>
      <FilterX size={15}/>{t("transactions.filter.clear")}</button>
  </div>
}
