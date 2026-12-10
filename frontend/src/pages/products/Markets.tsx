// Store table: one market per chain; printed store variants (branches, OCR spellings) can move between markets.
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, eur } from '../../api'
import { Hint } from '../../components/Hint'
import { MarketSelect } from '../../components/MarketSelect'
import { Menu } from '../../components/Menu'
import { toast, toastError } from '../../components/Toast'
import { NameForm } from '../../components/NameForm'

export function Markets() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['markets'], queryFn: api.markets })
  const [renaming, setRenaming] = useState<number | null>(null)
  const [open, setOpen] = useState<number | null>(null)
  const done = (msg: string) => { toast(msg, { kind: 'ok' }); void qc.invalidateQueries() }
  const rename = (id: number, name: string) => void api.renameMarket(id, name).then(m => {
    setRenaming(null); done(m.merged ? `Mit ${m.name} zusammengeführt` : 'Umbenannt')
  }, toastError)
  const remove = (id: number, name: string) => { if (confirm(`Markt „${name}“ löschen?`)) void api.deleteMarket(id).then(() => done('Gelöscht'), toastError) }

  return (
    <div className="card">
      <div className="mb-2 flex items-center gap-2"><h2 className="card-title">Märkte</h2>
        <Hint text="Ein Markt pro Kette. Neue Filialen ordnet die App beim Upload automatisch zu. Umbenennen auf einen vorhandenen Namen führt beide zusammen." /></div>
      <ul className="divide-y divide-line">
        {(q.data ?? []).map(m => (
          <li key={m.id} className="py-2">
            {renaming === m.id ? <NameForm initial={m.name} label="Name des Markts" onSubmit={n => rename(m.id, n)} onCancel={() => setRenaming(null)} /> : (
              <div className="flex items-center gap-2">
                <button className="flex min-w-0 flex-1 items-baseline gap-2 text-left" aria-expanded={open === m.id} onClick={() => setOpen(open === m.id ? null : m.id)}>
                  <span className="min-w-0 flex-1"><span className="block break-words font-medium">{m.name}</span>
                    <span className="block text-xs text-muted">{m.receipts} Belege · {m.stores.length} {m.stores.length === 1 ? 'Filiale' : 'Filialen'}</span></span>
                  <span className="w-20 whitespace-nowrap text-right text-sm">{eur(m.total)}</span>
                </button>
                <Menu label={`${m.name}: mehr`} items={[
                  { label: 'Umbenennen', icon: 'edit', onClick: () => setRenaming(m.id) },
                  { label: 'Löschen', icon: 'trash', danger: true, hidden: m.stores.length > 0, onClick: () => remove(m.id, m.name) },
                ]} />
              </div>)}
            {open === m.id && (
              <ul className="mt-2 space-y-2 border-l border-line pl-3 text-sm">
                {m.stores.map(s => (
                  <li key={s.id} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className="min-w-0 flex-1 break-words">{s.name}<span className="block text-xs text-muted">{s.address ?? 'ohne Adresse'}</span></span>
                    <MarketSelect storeId={s.id} marketId={m.id} label={`Markt für ${s.name}`} />
                  </li>))}
              </ul>)}
          </li>))}
        {q.data && !q.data.length && <li className="py-6 text-center text-sm text-muted">Noch keine Märkte</li>}
      </ul>
    </div>
  )
}
