import { useEffect, useRef } from "react"
import { ChevronDown, FilterX, Search } from "lucide-react"
import type { Category } from "@/api/generated"
import { Picker, type PickerOption } from "@/components/Picker"
import { Segmented } from "@/components/ui"
import type { TxSearch } from "@/lib/filters"
import { UNCATEGORISED } from "@/lib/stats"

export function categoryOptions(categories: Category[], withNone = false): PickerOption[] {
  const sorted = [...categories].sort((a, b) => a.group.localeCompare(b.group) || a.name.localeCompare(b.name))
  return [
    ...(withNone ? [{ value: String(UNCATEGORISED), label: "Uncategorised", color: "#8a8f98", group: "None" }] : []),
    ...sorted.map(category => ({ value: String(category.id), label: category.name, color: category.color, group: category.group })),
  ]
}

const NO_CATEGORY = "none"

/** Category choices for editing bookings, led by "No category", which hands them back to the rules. */
export const editOptions = (categories: Category[]): PickerOption[] =>
  [{ value: NO_CATEGORY, label: "No category (use rules)", group: "Reset" }, ...categoryOptions(categories)]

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
  earliest: string
  latest: string
}

export function FilterBar({ search, update, categories, tags, earliest, latest }: Props) {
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
    ? categoryOptions(categories, true).find(option => option.value === chosenCategories[0])?.label ?? "Category"
    : chosenCategories.length ? `${chosenCategories.length} categories` : "All categories"

  return <div className="filters">
    <label className="search">
      <Search size={16}/>
      <input ref={input} className="input" type="search" placeholder="Search payee, purpose, IBAN, tag or amount" aria-label="Search bookings"
        value={search.q ?? ""} onChange={event => update({ q: event.target.value || undefined })}/>
      {!search.q && <kbd>/</kbd>}
    </label>
    <input className="input" type="date" aria-label="From date" min={earliest} max={latest} value={search.from ?? ""}
      onChange={event => update({ from: event.target.value || undefined })}/>
    <input className="input" type="date" aria-label="To date" min={earliest} max={latest} value={search.to ?? ""}
      onChange={event => update({ to: event.target.value || undefined })}/>
    <Picker multiple options={categoryOptions(categories, true)} selected={chosenCategories} placeholder="Filter categories…"
      onSelect={value => update({ categories: toggle(search.categories, Number(value)) })}
      trigger={props => <button type="button" className="btn" {...props}>{categoryLabel}<ChevronDown size={14}/></button>}/>
    <Picker multiple options={tags.map(tag => ({ value: tag, label: tag }))} selected={search.tags ?? []} placeholder="Filter tags…"
      onSelect={value => update({ tags: toggle(search.tags, value) })}
      trigger={props => <button type="button" className="btn" disabled={!tags.length} {...props}>
        {search.tags?.length ? `Tags: ${search.tags.join(", ")}` : "All tags"}<ChevronDown size={14}/></button>}/>
    <Segmented label="Direction" value={search.direction ?? "all"} onChange={value => update({ direction: value === "all" ? undefined : value })}
      options={[["all", "All"], ["out", "Out"], ["in", "In"]] as const}/>
    <input className="input" type="number" min={0} step="0.01" style={{ width: 110 }} placeholder="Min €" aria-label="Minimum amount in euros"
      value={search.min ?? ""} onChange={event => update({ min: event.target.value === "" ? undefined : Number(event.target.value) })}/>
    <input className="input" type="number" min={0} step="0.01" style={{ width: 110 }} placeholder="Max €" aria-label="Maximum amount in euros"
      value={search.max ?? ""} onChange={event => update({ max: event.target.value === "" ? undefined : Number(event.target.value) })}/>
    <label className="check"><input type="checkbox" checked={Boolean(search.uncategorised)}
      onChange={event => update({ uncategorised: event.target.checked || undefined })}/>Uncategorised</label>
    <label className="check"><input type="checkbox" checked={Boolean(search.recurring)}
      onChange={event => update({ recurring: event.target.checked ? "any" : undefined })}/>Recurring</label>
    <button type="button" className="btn ghost" onClick={() => update({ q: undefined, from: undefined, to: undefined, categories: undefined,
      tags: undefined, direction: undefined, min: undefined, max: undefined, uncategorised: undefined, recurring: undefined })}>
      <FilterX size={15}/>Clear</button>
  </div>
}
