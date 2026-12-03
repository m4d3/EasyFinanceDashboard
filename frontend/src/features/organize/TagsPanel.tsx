import { Link } from "@tanstack/react-router"
import { Trash2 } from "lucide-react"
import { useFeedback } from "@/components/feedback"
import { Card, Empty, Failure, Loading } from "@/components/ui"
import { useT } from "@/i18n"
import { call, sdk, useDataMutation, useTags } from "@/lib/api"
import { InlineText } from "./CategoriesPanel"

export function TagsPanel() {
  const t = useT()
  const tags = useTags()
  const { confirm, fail, notify } = useFeedback()
  const rename = useDataMutation((body: { old: string; new: string }) => call(sdk.renameTag({ body })))
  const remove = useDataMutation((tag: string) => call(sdk.deleteTag({ path: { tag } })))

  if (tags.isPending) return <Loading what={t("organize.tags.loading")}/>
  if (tags.error) return <Failure error={tags.error}/>
  if (!tags.data.length) return <Card><Empty title={t("organize.tags.emptyTitle")}>{t("organize.tags.emptyBody")}</Empty></Card>

  async function destroy(tag: string, count: number) {
    const ok = await confirm({ title: t("organize.tags.deleteTitle", { tag }), confirm: t("organize.tags.deleteConfirm"), danger: true,
      body: t("organize.tags.deleteBody", { n: count }) })
    if (ok) remove.mutate(tag, { onError: fail, onSuccess: () => notify(t("organize.tags.deleted", { tag })) })
  }

  return <Card title={t("organize.tags.title", { n: tags.data.length })} hint={t("organize.tags.hint")}>
    <table className="table">
      <thead><tr><th>{t("organize.tags.tag")}</th><th className="num">{t("organize.tags.bookings")}</th><th/></tr></thead>
      <tbody>{tags.data.map(tag => <tr key={tag.name}>
        <td><InlineText label={t("organize.tags.nameLabel")} value={tag.name} onSave={name => rename.mutate({ old: tag.name, new: name }, { onError: fail })}/></td>
        <td className="num"><Link to="/transactions" search={{ tags: [tag.name] }}>{tag.count}</Link></td>
        <td className="num"><button type="button" className="btn small icon ghost danger" aria-label={t("organize.tags.deleteLabel", { tag: tag.name })} onClick={() => void destroy(tag.name, tag.count)}><Trash2 size={15}/></button></td>
      </tr>)}</tbody>
    </table>
  </Card>
}
