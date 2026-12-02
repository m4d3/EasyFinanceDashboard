import { ChevronDown, Tag, TagsIcon, X } from "lucide-react"
import type { Category } from "@/api/generated"
import { Picker } from "@/components/Picker"
import { plural } from "@/lib/format"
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
  const tagOptions = tags.map(tag => ({ value: tag, label: tag }))
  return <div className="bulk-bar" role="toolbar" aria-label="Edit selected bookings">
    <strong>{plural(ids.length, "selected", "selected")}</strong>
    <Picker options={editOptions(categories)} selected={[]}
      placeholder="Set category…" onSelect={value => void editing.setCategory(ids, chosenCategory(value))}
      trigger={props => <button type="button" className="btn small" {...props}>Set category<ChevronDown size={14}/></button>}/>
    <Picker options={tagOptions} selected={[]} placeholder="Type a tag…" onCreate={tag => void editing.addTag(ids, tag)}
      onSelect={tag => void editing.addTag(ids, tag)}
      trigger={props => <button type="button" className="btn small" {...props}><Tag size={14}/>Add tag</button>}/>
    <Picker options={tagOptions} selected={[]} placeholder="Tag to remove…" onSelect={tag => void editing.removeTag(ids, tag)}
      trigger={props => <button type="button" className="btn small" disabled={!tags.length} {...props}><TagsIcon size={14}/>Remove tag</button>}/>
    <button type="button" className="btn small icon" aria-label="Clear selection" onClick={clear}><X size={15}/></button>
  </div>
}
