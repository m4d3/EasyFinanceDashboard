import type { ReactNode } from "react"
import { useT } from "@/i18n"
import { type Books, useBooks } from "@/lib/books"
import { Failure, Loading, NoData } from "./ui"

/** Renders its page only once bookings exist; otherwise loading, error or first-run guidance. */
export function WithBooks({ children }: { children: (books: Books) => ReactNode }) {
  const t = useT()
  const { books, loading, error, retry } = useBooks()
  if (loading) return <Loading what={t("components.loading.bookings")}/>
  if (error || !books) return <Failure error={error} retry={retry}/>
  if (!books.txs.length) return <NoData/>
  return <>{children(books)}</>
}
