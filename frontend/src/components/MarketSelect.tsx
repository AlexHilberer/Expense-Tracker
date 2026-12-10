import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api'
import { NameForm } from '../pages/products/ProductTree'
import { toast, toastError } from './Toast'

const NEW = 'new'

// Moves a printed store (with all its receipts) to another market or a new one.
export function MarketSelect({ storeId, marketId, label = 'Markt' }: { storeId: number; marketId: number | null; label?: string }) {
  const qc = useQueryClient()
  const markets = useQuery({ queryKey: ['markets'], queryFn: api.markets, staleTime: 30000 })
  const [naming, setNaming] = useState(false)
  const move = (body: { market_id: number } | { name: string }) => void api.setStoreMarket(storeId, body).then(m => {
    setNaming(false)
    toast(`Zu ${m.name} verschoben`, { kind: 'ok' })
    void qc.invalidateQueries()
  }, toastError)
  if (naming) return <NameForm label="Neuer Markt" onSubmit={name => move({ name })} onCancel={() => setNaming(false)} />
  return (
    <select className="input min-w-0 max-w-full" aria-label={label} value={marketId ?? ''}
            onChange={e => (e.target.value === NEW ? setNaming(true) : move({ market_id: Number(e.target.value) }))}>
      {marketId === null && <option value="">–</option>}
      {(markets.data ?? []).map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
      <option value={NEW}>Neuer Markt…</option>
    </select>
  )
}
