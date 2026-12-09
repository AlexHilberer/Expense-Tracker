import { useNavigate } from '@tanstack/react-router'
import { useMemo } from 'react'
import { api } from '../api'
import { emptyLine } from './receipt/problems'
import { Workspace } from './receipt/Workspace'

export function ManualEntry() {
  const nav = useNavigate()
  const data = useMemo(() => ({ store_chain: '', store_address: null, date: new Date().toISOString().slice(0, 10), time: null, currency: 'EUR',
    total: null, payment_methods: [], card_last4: null, vat: [], tse: { till_serial: null, transaction_number: null, signature_counter: null, start: null },
    printed_savings_summary: null, notes: '', lines: [emptyLine()], receipt_adjustments: [] }), [])
  return (
    <div className="space-y-4">
      <h1 className="text-2xl md:text-3xl font-semibold tracking-tight">Beleg manuell erfassen</h1>
      <Workspace initial={data} saveLabel="Beleg speichern"
                 onSave={async d => { const r = await api.manual(d); await nav({ to: '/receipts/$id', params: { id: String(r.id) } }) }} />
    </div>
  )
}
