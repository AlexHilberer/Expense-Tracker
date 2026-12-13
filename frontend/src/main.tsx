import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createRootRoute, createRoute, createRouter, RouterProvider } from '@tanstack/react-router'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { AuthGate } from './components/AuthGate'
import { Layout } from './components/Layout'
import '@fontsource-variable/inter'
import './index.css'
import { Analyse, type AnalyseSearch } from './pages/Analyse'
import { Capture } from './pages/Capture'
import { Debug } from './pages/Debug'
import { ManualEntry } from './pages/ManualEntry'
import { ProductDetail, Products } from './pages/Products'
import { ReceiptDetail, type ReceiptSearch } from './pages/ReceiptDetail'
import { Start } from './pages/Start'
import { Receipts, type ReceiptsSearch } from './pages/Receipts'
import { Review, type ReviewSearch } from './pages/Review'
import './queue'

const str = (v: unknown) => (typeof v === 'string' && v ? v : undefined)
const root = createRootRoute({ component: Layout })
const routes = [
  createRoute({ getParentRoute: () => root, path: '/', component: Start }),
  createRoute({ getParentRoute: () => root, path: '/analyse', component: Analyse,
                validateSearch: (s: Record<string, unknown>): AnalyseSearch => ({
                  view: s.view === 'range' || s.view === 'insights' ? s.view : undefined,
                  p: ['week', 'month', 'year'].includes(s.p as string) ? s.p as AnalyseSearch['p'] : undefined,
                  d: str(s.d), cat: str(s.cat), sel: str(s.sel), from: str(s.from), to: str(s.to),
                  g: ['day', 'week', 'month'].includes(s.g as string) ? s.g as AnalyseSearch['g'] : undefined,
                  by: ['category', 'store'].includes(s.by as string) ? s.by as AnalyseSearch['by'] : undefined,
                  cats: str(s.cats), pcat: str(s.pcat), pids: typeof s.pids === 'number' ? String(s.pids) : str(s.pids) }) }),
  createRoute({ getParentRoute: () => root, path: '/capture', component: Capture }),
  createRoute({ getParentRoute: () => root, path: '/receipts', component: Receipts,
                validateSearch: (s: Record<string, unknown>): ReceiptsSearch => ({ market: s.market ? String(s.market) : undefined, cat: str(s.cat), from: str(s.from), to: str(s.to) }) }),
  createRoute({ getParentRoute: () => root, path: '/receipts/new', component: ManualEntry }),
  createRoute({ getParentRoute: () => root, path: '/receipts/$id', component: ReceiptDetail,
                validateSearch: (s: Record<string, unknown>): ReceiptSearch => ({ review: s.review === true || s.review === 'true' || undefined }) }),
  createRoute({ getParentRoute: () => root, path: '/receipts/$id/debug', component: Debug }),
  createRoute({ getParentRoute: () => root, path: '/review', component: Review,
                validateSearch: (s: Record<string, unknown>): ReviewSearch => ({ finished: s.finished === true || s.finished === 'true' || undefined }) }),
  createRoute({ getParentRoute: () => root, path: '/products', component: Products }),
  createRoute({ getParentRoute: () => root, path: '/products/$id', component: ProductDetail }),
]
const router = createRouter({ routeTree: root.addChildren(routes), defaultPreload: 'intent' })
declare module '@tanstack/react-router' { interface Register { router: typeof router } }

const qc = new QueryClient({ defaultOptions: { queries: { staleTime: 5000, refetchOnWindowFocus: true } } })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={qc}><AuthGate><RouterProvider router={router} /></AuthGate></QueryClientProvider>
  </StrictMode>,
)
