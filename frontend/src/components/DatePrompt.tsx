// The receipt shows no date: ask for it; skipping uses the upload date.
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, fmtDate, type Receipt } from '../api'
import { Icon } from './Icon'
import { toastError } from './Toast'

const today = () => new Date().toISOString().slice(0, 10)

export function DatePrompt({ receiptId, uploadDate, onDone }: { receiptId: number; uploadDate: string | null; onDone?: (r: Receipt) => void }) {
  const qc = useQueryClient()
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(false)
  const save = async (date: string | null) => {
    setBusy(true)
    try { const r = await api.setDate(receiptId, date); await qc.invalidateQueries(); onDone?.(r) } catch (e) { toastError(e) } finally { setBusy(false) }
  }
  return (
    <section className="rounded-2xl border border-rose-400/30 bg-rose-500/10 p-3" aria-label="Datum fehlt">
      <div className="mb-2 flex items-center gap-2 text-sm"><Icon name="calendar" className="text-rose-300" /><b>Datum fehlt</b></div>
      <div className="flex flex-wrap items-center gap-2">
        <input type="date" className="input min-w-0 flex-1" aria-label="Einkaufsdatum" value={value} max={today()} onChange={e => setValue(e.target.value)} />
        <button className="btn gap-1" disabled={!value || busy} onClick={() => void save(value)}><Icon name="check" />Speichern</button>
        <button className="btn-light" disabled={busy} onClick={() => void save(null)}>Upload-Datum{uploadDate ? ` ${fmtDate(uploadDate)}` : ''}</button>
      </div>
    </section>
  )
}
