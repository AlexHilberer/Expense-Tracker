// Start: capture a receipt, see what needs checking, and a shallow look at this calendar week. Depth lives in Analyse.
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { useMemo } from 'react'
import { api, eur } from '../api'
import { Avatar } from '../components/Avatar'
import { CaptureBox } from '../components/CaptureBox'
import { Menu } from '../components/Menu'
import { ProcessingQueue } from '../components/ProcessingQueue'
import { Icon } from '../components/Icon'
import { Delta } from '../components/Kpi'
import { elapsedDays, label, parseIso, periodOf, range, shift } from '../period'
import { RankBars } from './analyse/RankBars'
import { ReceiptList } from './analyse/ReceiptList'
import { SpendChart } from './analyse/SpendChart'

function StartHeader() {
  const qc = useQueryClient()
  const nav = useNavigate()
  const me = useQuery({ queryKey: ['me'], queryFn: api.me }).data
  const name = me?.user?.name || me?.user?.email
  return (
    <header className="flex items-center gap-3 md:hidden">
      <div className="min-w-0 flex-1">
        <div className="text-xs text-muted">{new Date().toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' })}</div>
        <h1 className="text-xl font-semibold">{name ? `Hallo ${name.split(' ')[0]}` : 'Ausgaben'}</h1>
      </div>
      <Menu label="Konto" trigger={name ? <Avatar who={{ sub: null, name }} className="!size-9 !text-xs" /> : undefined} items={[
        { label: 'Uploads', icon: 'upload', onClick: () => void nav({ to: '/capture' }) },
        { label: 'Abmelden', icon: 'logout', hidden: !me?.enabled, onClick: () => void api.logout().then(() => qc.setQueryData(['me'], null)) },
      ]} />
    </header>
  )
}

export function Start() {
  const week = useMemo(() => periodOf('week', parseIso(undefined)), [])
  const cur = range(week), cmp = range(shift(week, -1))
  const ov = useQuery({ queryKey: ['overview', cur], queryFn: () => api.overview(cur) })
  const prev = useQuery({ queryKey: ['overview', cmp], queryFn: () => api.overview(cmp) })
  const cats = useQuery({ queryKey: ['catStats', undefined, cur], queryFn: () => api.catStats(cur) })
  const review = useQuery({ queryKey: ['review'], queryFn: api.review })
  const toCheck = review.data?.receipts ?? []
  const { title, sub } = label(week)
  const o = ov.data
  const perDay = o ? o.total / Math.max(elapsedDays(week), 1) : null

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <StartHeader />
      <CaptureBox />
      <ProcessingQueue />

      {toCheck.length > 0 && (
        <Link to="/receipts/$id" params={{ id: String(toCheck[0].id) }} search={{ review: true }}
              className="flex items-center gap-3 rounded-2xl border border-amber-400/30 bg-amber-400/10 px-4 py-3 hover:bg-amber-400/15">
          <Icon name="review" className="size-5 text-amber-300" />
          <span><b>{toCheck.length} {toCheck.length === 1 ? 'Beleg' : 'Belege'}</b> zu prüfen</span>
          <Icon name="right" className="ml-auto size-5 text-amber-200" />
        </Link>
      )}

      <section className="card">
        <div className="flex flex-wrap items-baseline gap-x-3">
          <h2 className="text-lg font-semibold">{title}</h2><span className="text-sm text-muted">{sub}</span>
          <Link to="/analyse" className="ml-auto inline-flex items-center gap-1 text-sm link">Analyse <Icon name="arrow" /></Link>
        </div>
        <div className="mt-2 grid items-end gap-4 md:grid-cols-[auto_1fr]">
          <div>
            <div className="flex items-baseline gap-3">
              <span className="text-4xl font-semibold tracking-tight">{eur(o?.total)}</span>
              {o && prev.data && <Delta now={o.total} before={prev.data.total} />}
            </div>
            <div className="mt-1 text-sm text-muted">Vorwoche gesamt {eur(prev.data?.total)}</div>
            <dl className="mt-4 grid grid-cols-3 gap-4 text-sm md:gap-6">
              <div><dt className="whitespace-nowrap text-xs text-muted">Einkäufe</dt><dd className="text-lg font-medium">{o?.receipts ?? '–'}</dd></div>
              <div><dt className="whitespace-nowrap text-xs text-muted">Ø pro Tag</dt><dd className="text-lg font-medium">{eur(perDay)}</dd></div>
              <div><dt className="whitespace-nowrap text-xs text-muted">Gespart</dt><dd className="text-lg font-medium text-emerald-300">{eur(o?.discounts.saved)}</dd></div>
            </dl>
          </div>
          <SpendChart period={week} selected={null} onPick={() => {}} height={170} compact />
        </div>
      </section>

      <div className="grid gap-4 md:grid-cols-3 [&>*]:min-w-0">
        <section className="card">
          <h2 className="card-title mb-3">Kategorien</h2>
          <RankBars rows={(cats.data ?? []).filter(c => !c.id.startsWith('_')).slice(0, 5).map(c => ({ id: c.id, name: c.name, total: c.total }))}
                    empty="Diese Woche noch nichts eingekauft." />
        </section>
        <section className="card">
          <h2 className="card-title mb-3">Märkte</h2>
          <RankBars rows={(o?.by_store ?? []).slice(0, 5).map(s => ({ id: s.store, name: s.store, total: s.total }))} empty="Diese Woche noch nichts eingekauft." />
        </section>
        <ReceiptList range={cur} title="Einkäufe" />
      </div>
    </div>
  )
}
