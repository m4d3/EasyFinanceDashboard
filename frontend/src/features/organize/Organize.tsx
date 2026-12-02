import { useNavigate, useSearch } from "@tanstack/react-router"
import { PageHead } from "@/components/ui"
import { CategoriesPanel } from "./CategoriesPanel"
import { RulesPanel } from "./RulesPanel"
import { TagsPanel } from "./TagsPanel"

const tabs = [["categories", "Categories"], ["rules", "Rules"], ["tags", "Tags"]] as const

export function Organize() {
  const { tab = "categories" } = useSearch({ from: "/organize" })
  const navigate = useNavigate({ from: "/organize" })
  return <>
    <PageHead title="Categories & rules" subtitle="Rules sort every import automatically; your manual choices always win."/>
    <div className="tabs" role="tablist">
      {tabs.map(([key, label]) => <button key={key} type="button" role="tab" aria-selected={tab === key}
        onClick={() => void navigate({ search: { tab: key === "categories" ? undefined : key } })}>{label}</button>)}
    </div>
    {tab === "categories" && <CategoriesPanel/>}
    {tab === "rules" && <RulesPanel/>}
    {tab === "tags" && <TagsPanel/>}
  </>
}
