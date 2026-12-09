// The receipt shows no date: ask for it; skipping uses the upload date.
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, fmtDate, type Receipt } from '../api'

export function DatePrompt({ receiptId, uploadDate, onDone }: { receiptId: number; uploadDate: string | null; onDone?: (r: Receipt) => void }) {
  const qc = useQueryClient()
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(false)
  const save = async (date: string | null) => {
    setBusy(true)
    try { const r = await api.setDate(receiptId, date); await qc.invalidateQueries(); onDone?.(r) } finally { setBusy(false) }
  }
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <span>Kein Datum auf dem Beleg. Wann war der Einkauf?</span>
      <input type="date" className="input" value={value} max={new Date().toISOString().slice(0, 10)} onChange={e => setValue(e.target.value)} />
      <button className="btn" disabled={!value || busy} onClick={() => void save(value)}>Datum speichern</button>
      <button className="btn-light" disabled={busy} onClick={() => void save(null)}>Überspringen – Upload-Datum ({uploadDate ? fmtDate(uploadDate) : 'heute'})</button>
    </div>
  )
}
