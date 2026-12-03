import { ChevronDown, Tag, TagsIcon, X } from "lucide-react"
import type { Category } from "@/api/generated"
import { Picker } from "@/components/Picker"
import { useT } from "@/i18n"
import { chosenCategory, editOptions } from "./FilterBar"
import type { useEditing } from "./useEditing"

interface Props {
  ids: number[]
  categories: Category[]
  tags: string[]
  editing: ReturnType<typeof useEditing>
  clear: () => void
}

/** Floating action bar for the selected rows. */
export function BulkBar({ ids, categories, tags, editing, clear }: Props) {
  const t = useT()
  const tagOptions = tags.map(tag => ({ value: tag, label: tag }))
  return <div className="bulk-bar" role="toolbar" aria-label={t("transactions.bulk.label")}>
    <strong>{t("transactions.bulk.selected", { n: ids.length })}</strong>
    <Picker options={editOptions(categories)} selected={[]}
      placeholder={t("transactions.bulk.categoryPlaceholder")} onSelect={value => void editing.setCategory(ids, chosenCategory(value))}
      trigger={props => <button type="button" className="btn small" {...props}>{t("transactions.bulk.setCategory")}<ChevronDown size={14}/></button>}/>
    <Picker options={tagOptions} selected={[]} placeholder={t("transactions.bulk.tagPlaceholder")} onCreate={tag => void editing.addTag(ids, tag)}
      onSelect={tag => void editing.addTag(ids, tag)}
      trigger={props => <button type="button" className="btn small" {...props}><Tag size={14}/>{t("transactions.bulk.addTag")}</button>}/>
    <Picker options={tagOptions} selected={[]} placeholder={t("transactions.bulk.removePlaceholder")} onSelect={tag => void editing.removeTag(ids, tag)}
      trigger={props => <button type="button" className="btn small" disabled={!tags.length} {...props}><TagsIcon size={14}/>{t("transactions.bulk.removeTag")}</button>}/>
    <button type="button" className="btn small icon" aria-label={t("transactions.bulk.clear")} onClick={clear}><X size={15}/></button>
  </div>
}
