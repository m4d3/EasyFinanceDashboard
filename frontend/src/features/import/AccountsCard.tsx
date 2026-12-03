import type { Account } from "@/api/generated"
import { useFeedback } from "@/components/feedback"
import { Card } from "@/components/ui"
import { useT } from "@/i18n"
import { call, sdk, useAccounts, useDataMutation } from "@/lib/api"
import { type AccountKind, KIND_NAMES, formatDate } from "@/lib/format"
import { InlineText } from "../organize/CategoriesPanel"
import { KIND_ICONS } from "./FilePreview"

/** Every imported account with its kind. The kind matters: card and wallet accounts let the
 * app recognise monthly card settlements and PayPal top-ups as transfers instead of spending. */
export function AccountsCard() {
  const t = useT()
  const accounts = useAccounts()
  const { fail } = useFeedback()
  const save = useDataMutation((body: { key: string; name: string; kind: AccountKind }) => call(sdk.updateAccount({ body })))
  if (!accounts.data?.length) return null
  const update = (account: Account, change: Partial<{ name: string; kind: AccountKind }>) =>
    save.mutate({ key: account.key, name: account.name, kind: account.kind, ...change }, { onError: fail })

  return <Card title={t("import.accounts.title")} hint={t("import.accounts.hint")}>
    <table className="table">
      <thead><tr><th>{t("import.accounts.account")}</th><th>{t("import.accounts.kind")}</th><th>{t("import.accounts.bank")}</th><th>{t("import.accounts.bookings")}</th><th>{t("import.accounts.range")}</th></tr></thead>
      <tbody>{accounts.data.map(account => {
        const Icon = KIND_ICONS[account.kind]
        return <tr key={account.key}>
          <td><span className="row" style={{ gap: 6, flexWrap: "nowrap" }}><Icon size={15} className="muted"/>
            <InlineText label={t("import.accounts.nameLabel")} value={account.name} onSave={name => update(account, { name })}/></span></td>
          <td><select className="select" aria-label={t("import.accounts.kindLabel", { name: account.name })} value={account.kind}
            onChange={event => update(account, { kind: event.target.value as AccountKind })}>
            {Object.entries(KIND_NAMES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></td>
          <td className="muted">{account.bank || "–"}</td>
          <td className="num">{account.transactions}</td>
          <td className="muted">{account.first_date && account.last_date ? `${formatDate(account.first_date)} – ${formatDate(account.last_date)}` : "–"}</td>
        </tr>
      })}</tbody>
    </table>
  </Card>
}
