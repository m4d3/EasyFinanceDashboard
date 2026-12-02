import { Link } from "@tanstack/react-router"
import { Trash2 } from "lucide-react"
import { useFeedback } from "@/components/feedback"
import { Card, Empty, Failure, Loading } from "@/components/ui"
import { call, sdk, useDataMutation, useTags } from "@/lib/api"
import { plural } from "@/lib/format"
import { InlineText } from "./CategoriesPanel"

export function TagsPanel() {
  const tags = useTags()
  const { confirm, fail, notify } = useFeedback()
  const rename = useDataMutation((body: { old: string; new: string }) => call(sdk.renameTag({ body })))
  const remove = useDataMutation((tag: string) => call(sdk.deleteTag({ path: { tag } })))

  if (tags.isPending) return <Loading what="tags"/>
  if (tags.error) return <Failure error={tags.error}/>
  if (!tags.data.length) return <Card><Empty title="No tags yet">Tags group bookings across categories, for example a holiday or a renovation.
    Select bookings on the Transactions page and choose “Add tag”, or let a rule add them.</Empty></Card>

  async function destroy(tag: string, count: number) {
    const ok = await confirm({ title: `Delete tag “${tag}”?`, confirm: "Delete tag", danger: true,
      body: `It is removed from ${plural(count, "booking")} and from every rule. This cannot be undone.` })
    if (ok) remove.mutate(tag, { onError: fail, onSuccess: () => notify(`Deleted tag ${tag}.`) })
  }

  return <Card title={plural(tags.data.length, "tag")} hint="Click a name to rename it; renaming onto an existing tag merges both.">
    <table className="table">
      <thead><tr><th>Tag</th><th className="num">Bookings</th><th/></tr></thead>
      <tbody>{tags.data.map(tag => <tr key={tag.name}>
        <td><InlineText label="Tag name" value={tag.name} onSave={name => rename.mutate({ old: tag.name, new: name }, { onError: fail })}/></td>
        <td className="num"><Link to="/transactions" search={{ tags: [tag.name] }}>{tag.count}</Link></td>
        <td className="num"><button type="button" className="btn small icon ghost danger" aria-label={`Delete tag ${tag.name}`} onClick={() => void destroy(tag.name, tag.count)}><Trash2 size={15}/></button></td>
      </tr>)}</tbody>
    </table>
  </Card>
}
