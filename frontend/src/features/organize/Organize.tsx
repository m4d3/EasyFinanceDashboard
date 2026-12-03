import { useNavigate, useSearch } from "@tanstack/react-router"
import { PageHead } from "@/components/ui"
import { useT } from "@/i18n"
import { CategoriesPanel } from "./CategoriesPanel"
import { RulesPanel } from "./RulesPanel"
import { TagsPanel } from "./TagsPanel"

const tabs = [["categories", "organize.tab.categories"], ["rules", "organize.tab.rules"], ["tags", "organize.tab.tags"]] as const

export function Organize() {
  const t = useT()
  const { tab = "categories" } = useSearch({ from: "/organize" })
  const navigate = useNavigate({ from: "/organize" })
  return <>
    <PageHead title={t("organize.title")} subtitle={t("organize.subtitle")}/>
    <div className="tabs" role="tablist">
      {tabs.map(([key, label]) => <button key={key} type="button" role="tab" aria-selected={tab === key}
        onClick={() => void navigate({ search: { tab: key === "categories" ? undefined : key } })}>{t(label)}</button>)}
    </div>
    {tab === "categories" && <CategoriesPanel/>}
    {tab === "rules" && <RulesPanel/>}
    {tab === "tags" && <TagsPanel/>}
  </>
}
