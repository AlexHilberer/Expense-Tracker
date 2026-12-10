import { useQuery } from '@tanstack/react-query'
import { Link, Outlet } from '@tanstack/react-router'
import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../api'
import { list, subscribe } from '../queue'
import { Icon } from './Icon'
import { Avatar } from './Avatar'
import { AssistantPanel } from './Assistant'
import { Toaster } from './Toast'

const NAV = [
  { to: '/', label: 'Start', icon: 'capture' },
  { to: '/review', label: 'Prüfen', icon: 'review' },
  { to: '/receipts', label: 'Belege', icon: 'receipts' },
  { to: '/analyse', label: 'Analyse', icon: 'analyse' },
  { to: '/products', label: 'Produkte', icon: 'products' },
] as const

function useQueueSize() {
  const [n, setN] = useState(0)
  useEffect(() => { const up = () => void list().then(l => setN(l.length)); up(); return subscribe(up) }, [])
  return n
}

export function Layout() {
  const review = useQuery({ queryKey: ['review'], queryFn: api.review, refetchInterval: 15000 })
  const toReview = review.data?.receipts.length ?? 0
  const queued = useQueueSize()
  const qc = useQueryClient()
  const user = useQuery({ queryKey: ['me'], queryFn: api.me }).data
  const name = user?.user?.name || user?.user?.email
  const logout = () => void api.logout().then(() => qc.setQueryData(['me'], null))
  return (
    <div className="min-h-screen pb-20 md:pb-0 md:pl-60">
      <nav className="fixed bottom-0 inset-x-0 z-20 flex justify-around border-t border-line bg-[#0c111d]
                      md:inset-y-0 md:left-0 md:right-auto md:w-60 md:flex-col md:justify-start md:border-t-0 md:border-r md:px-4 md:py-6 md:gap-1">
        <div className="hidden md:flex items-center gap-3 px-2 pb-8">
          <div className="size-9 rounded-xl bg-gradient-to-br from-violet-500 to-cyan-400 shadow-lg shadow-violet-700/40 grid place-items-center">
            <Icon name="overview" className="size-5 text-white" />
          </div>
          <div><div className="font-semibold leading-tight">Ausgaben</div><div className="text-xs text-muted">Haushaltsbuch</div></div>
        </div>
        {NAV.map(n => (
          <Link key={n.to} to={n.to} activeOptions={{ exact: n.to === '/' }}
                className="relative flex flex-col items-center gap-0.5 px-2 py-2 text-[11px] text-muted hover:text-ink transition
                           md:flex-row md:gap-3 md:rounded-xl md:px-3 md:py-2.5 md:text-sm md:hover:bg-white/5"
                activeProps={{ className: '!text-ink md:bg-gradient-to-r md:from-violet-600/25 md:to-cyan-600/10 md:ring-1 md:ring-violet-400/20' }}>
            <Icon name={n.icon} className="size-5" />
            <span>{n.label}</span>
            {n.to === '/review' && toReview > 0 && <span className="absolute -top-0.5 left-1/2 ml-2.5 rounded-full bg-amber-400 px-1.5 text-[10px] font-semibold leading-4 text-black md:static md:ml-auto md:bg-amber-400/25 md:px-2 md:text-[11px] md:text-amber-200">{toReview}</span>}
            {n.to === '/' && queued > 0 && <span className="absolute -top-0.5 left-1/2 ml-2.5 rounded-full bg-cyan-400 px-1.5 text-[10px] font-semibold leading-4 text-black md:static md:ml-auto md:bg-cyan-400/25 md:px-2 md:text-[11px] md:text-cyan-200">{queued}</span>}
          </Link>
        ))}
        {user?.enabled && name && (
          <div className="hidden items-center gap-2 border-t border-line px-2 pt-4 text-sm md:mt-auto md:flex">
            <Avatar who={{ sub: null, name }} />
            <span className="min-w-0 flex-1 truncate text-ink">{name}</span>
            <button className="text-muted hover:text-ink" aria-label="Abmelden" title="Abmelden" onClick={logout}><Icon name="logout" /></button>
          </div>)}
      </nav>
      <main className="mx-auto max-w-7xl p-3 md:p-8">
        <Outlet />
      </main>
      <AssistantPanel />
      <Toaster />
    </div>
  )
}
