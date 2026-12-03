import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { createHashHistory, createRootRoute, createRoute, createRouter, type ErrorComponentProps, Outlet, RouterProvider } from "@tanstack/react-router"
import "@fontsource-variable/dm-sans"
import "./styles.css"
import "./lib/theme"
import { useT } from "./i18n"
import { useLocale } from "./lib/language"
import { FeedbackProvider } from "./components/feedback"
import { Sidebar } from "./components/Sidebar"
import { Overview } from "./features/overview/Overview"
import { Transactions } from "./features/transactions/Transactions"
import { Monthly } from "./features/periods/Monthly"
import { Yearly } from "./features/periods/Yearly"
import { Recurring } from "./features/recurring/Recurring"
import { Organize } from "./features/organize/Organize"
import { ImportPage } from "./features/import/ImportPage"
import { Settings } from "./features/settings/Settings"
import { parseSearch } from "./lib/filters"

function Shell() {
  // A language switch remounts the pages: figures formatted once and kept in a useMemo or a chart
  // option would otherwise stay in the old locale. Data stays in the query cache, view state in storage.
  const locale = useLocale()
  return <div className="shell" key={locale}>
    <Sidebar/>
    <main className="main"><div className="page"><Outlet/></div></main>
  </div>
}

const root = createRootRoute({ component: Shell })
const parent = { getParentRoute: () => root }
const transactionsRoute = createRoute({
  getParentRoute: () => root, path: "transactions", component: Transactions, validateSearch: parseSearch,
})
const organizeRoute = createRoute({
  getParentRoute: () => root, path: "organize", component: Organize,
  validateSearch: (raw: Record<string, unknown>): { tab?: "categories" | "rules" | "tags" } =>
    ({ tab: raw.tab === "rules" || raw.tab === "tags" ? raw.tab : undefined }),
})
const routeTree = root.addChildren([
  createRoute({ ...parent, path: "/", component: Overview }), transactionsRoute,
  createRoute({ ...parent, path: "monthly", component: Monthly }), createRoute({ ...parent, path: "yearly", component: Yearly }),
  createRoute({ ...parent, path: "recurring", component: Recurring }), organizeRoute,
  createRoute({ ...parent, path: "import", component: ImportPage }), createRoute({ ...parent, path: "settings", component: Settings }),
])
/** Shown instead of a blank window when a page fails to render. */
function PageError({ error }: ErrorComponentProps) {
  const t = useT()
  return <section className="card welcome" role="alert">
    <h1>{t("components.error.title")}</h1>
    <p className="muted">{error instanceof Error ? error.message : String(error)}</p>
    <p className="muted">{t("components.error.body")}</p>
    <button type="button" className="btn primary" onClick={() => location.reload()}>{t("components.error.reload")}</button>
  </section>
}

// Hash routes: the packaged app serves one static page, and reloads keep the current view.
const router = createRouter({ routeTree, history: createHashHistory(), defaultErrorComponent: PageError })
declare module "@tanstack/react-router" {
  interface Register { router: typeof router }
}

const queries = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } })
createRoot(document.getElementById("root")!).render(
  <StrictMode><QueryClientProvider client={queries}><FeedbackProvider><RouterProvider router={router}/></FeedbackProvider></QueryClientProvider></StrictMode>,
)
