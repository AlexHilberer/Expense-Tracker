import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { api, fmtAmount, type Category, type Range } from '../../api'
import { Icon } from '../../components/Icon'
import { RankBars } from './RankBars'

export function CategoryPanel({ cur, cmp, path, onPath, cats }: {
  cur: Range; cmp: Range; path: string[]; onPath: (p: string[]) => void; cats: Record<string, Category>
}) {
  const nav = useNavigate()
  const parent = path[path.length - 1]
  const isLeaf = !!cats[parent]?.is_leaf
  const now = useQuery({ queryKey: ['catStats', parent, cur], queryFn: () => api.catStats({ parent, ...cur }) })
  const before = useQuery({ queryKey: ['catStats', parent, cmp], queryFn: () => api.catStats({ parent, ...cmp }) })
  const products = useQuery({ queryKey: ['catItems', parent, cur], enabled: isLeaf, queryFn: () => api.catItems({ category_id: parent, limit: 12, ...cur }) })
  const prev = new Map((before.data ?? []).map(s => [s.id, s.total]))
  const rows = (now.data ?? []).map(s => ({
    id: s.id, total: s.total, before: prev.get(s.id) ?? 0, clickable: !s.id.startsWith('_') && s.id !== parent,
    name: s.id === parent ? `${s.name} (direkt)` : s.name, hint: `${s.items} Pos.`,
  }))
  return (
    <div className="card">
      <div className="flex flex-wrap items-baseline justify-between gap-x-2">
        <h2 className="card-title">Kategorien</h2>
        <span className="card-sub">antippen zum Aufklappen</span>
      </div>
      <nav className="mt-2 mb-3 flex flex-wrap items-center gap-1 text-xs">
        <button className={path.length ? 'link' : 'text-ink'} onClick={() => onPath([])}>Alle</button>
        {path.map((id, i) => (
          <span key={id} className="flex items-center gap-1 text-faint">›
            <button className={i < path.length - 1 ? 'link' : 'text-ink'} onClick={() => onPath(path.slice(0, i + 1))}>{cats[id]?.name ?? id}</button>
          </span>
        ))}
        {parent && <Link to="/receipts" search={{ cat: parent, from: cur.date_from, to: cur.date_to }} className="ml-auto inline-flex items-center gap-1 link">
          <Icon name="receipts" className="size-3.5" />Belege</Link>}
      </nav>
      {!isLeaf && <RankBars rows={rows} onPick={r => onPath([...path, r.id])} />}
      {isLeaf && (
        <div>
          <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">Produkte</h3>
          <RankBars empty="Keine Produkte in diesem Zeitraum."
                    rows={(products.data ?? []).map(p => ({ id: String(p.product_id), name: p.name, total: p.total, clickable: true,
                                                           hint: [`${p.items}×`, fmtAmount(p.amount, p.amount_unit)].filter(Boolean).join(' · ') }))}
                    onPick={r => nav({ to: '/products/$id', params: { id: r.id } })} />
        </div>
      )}
    </div>
  )
}
