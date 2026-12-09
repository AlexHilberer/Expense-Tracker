// Review workspace: photo with problem layers on the left, editable receipt on the right, linked both ways.
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, eur, type Receipt, type ReceiptJson, type Validation } from '../../api'
import { MARK_COLOR, MARK_LABEL, ReceiptImage, type Layer, type RowMark } from '../../components/ReceiptImage'
import { LineTable } from './LineTable'
import { HeaderFields, ProblemList } from './Panels'
import { analyse, draftSum, emptyLine, lineFromRow, lineRows, type Problem } from './problems'

type Line = ReceiptJson['lines'][number]
const LAYERS: [Layer, string][] = [['problems', 'Probleme'], ['all', 'Alle Zeilen'], ['none', 'Aus']]

function withItemIds(json: ReceiptJson, r?: Receipt): ReceiptJson {
  return { ...json, lines: json.lines.map((l, i) => ({ ...l, _item: r?.items[i]?.id })) }
}
const clean = (d: ReceiptJson): ReceiptJson => ({ ...d, lines: d.lines.map(({ _item, ...l }: Line) => l) })

export function Workspace({ receipt, initial, onSave, onSaved, saveLabel = 'Speichern & bestätigen', aside }: {
  receipt?: Receipt; initial: ReceiptJson; onSave: (d: ReceiptJson) => Promise<void>; onSaved?: (r: Receipt) => void
  saveLabel?: string; aside?: ReactNode
}) {
  const start = useMemo(() => withItemIds(initial, receipt), [initial, receipt])
  const [draft, setDraft] = useState<ReceiptJson>(start)
  const [validation, setValidation] = useState<Validation | null>(receipt?.validation ?? null)
  const [selLine, setSelLine] = useState<number | null>(null)
  const [selRow, setSelRow] = useState<string | null>(null)
  const [activeProblem, setActiveProblem] = useState<string | null>(null)
  const [layer, setLayer] = useState<Layer>('problems')
  const [zoom, setZoom] = useState(1)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  // a refetch (e.g. after a product change) refreshes the draft only if you have not edited it
  const shown = useRef(start)
  useEffect(() => {
    setDraft(d => (JSON.stringify(d) === JSON.stringify(shown.current) ? start : d))
    shown.current = start
  }, [start])

  const dirty = JSON.stringify(draft) !== JSON.stringify(start)
  useEffect(() => {
    if (!receipt) return
    const t = setTimeout(() => void api.validateDraft(receipt.id, clean(draft)).then(setValidation).catch(() => {}), dirty ? 400 : 0)
    return () => clearTimeout(t)
  }, [draft, receipt, dirty])

  const items = useMemo(() => draft.lines.map((l: Line) => receipt?.items.find(it => it.id === l._item)), [draft.lines, receipt])
  const { issues, marks, problems } = useMemo(() => analyse(draft, validation, items, receipt?.rows ?? null), [draft, validation, items, receipt])
  const counts = Object.values(marks).reduce((a, m) => ({ ...a, [m]: (a[m] ?? 0) + 1 }), {} as Record<RowMark, number>)
  const sum = draftSum(draft)
  const diff = draft.total === null || draft.total === undefined ? null : sum - draft.total
  const highlight = selLine !== null && draft.lines[selLine] ? lineRows(draft.lines[selLine]) : selRow ? [selRow] : []

  const selectLine = (i: number | null) => { setSelLine(i); setSelRow(null) }
  const onRowClick = (id: string) => {
    const i = draft.lines.findIndex((l: Line) => lineRows(l).includes(id))
    if (i >= 0) selectLine(i)
    else { setSelLine(null); setSelRow(id); setActiveProblem(`row-${id}`) }
  }
  const pick = (p: Problem) => { setActiveProblem(p.key); if (p.line !== undefined) selectLine(p.line); else if (p.row) { setSelLine(null); setSelRow(p.row) } }
  const adopt = (rowId: string) => {
    const row = receipt?.rows?.find(r => r.id === rowId)
    if (!row) return
    const order = receipt!.rows!.map(r => r.id)
    const pos = draft.lines.findIndex((l: Line) => (l.source_rows ?? []).some((s: string) => order.indexOf(s) > order.indexOf(rowId)))
    const at = pos < 0 ? draft.lines.length : pos
    setDraft(d => ({ ...d, lines: [...d.lines.slice(0, at), lineFromRow(row), ...d.lines.slice(at)] }))
    selectLine(at)
  }
  const save = async () => {
    setBusy(true); setError('')
    try { await onSave(clean(draft)) } catch (e) { setError(String(e)) } finally { setBusy(false) }
  }

  const hasImage = !!receipt?.documents.length
  return (
    <div className={`grid gap-4 ${hasImage ? 'lg:grid-cols-[minmax(0,4fr)_minmax(0,9fr)]' : ''}`}>
      {hasImage && (
        <div className="card !p-3 lg:sticky lg:top-4 lg:self-start">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <div className="seg !p-0.5 text-xs">{LAYERS.map(([k, l]) => <button key={k} className="!px-2 !py-0.5 !text-xs" aria-pressed={layer === k} onClick={() => setLayer(k)}>{l}</button>)}</div>
            <div className="ml-auto flex items-center gap-1">
              <button className="btn-light !px-2 !py-0.5" aria-label="verkleinern" disabled={zoom <= 1} onClick={() => setZoom(z => Math.max(1, z - 0.5))}>−</button>
              <span className="w-10 text-center text-xs text-muted">{zoom * 100} %</span>
              <button className="btn-light !px-2 !py-0.5" aria-label="vergrößern" disabled={zoom >= 3} onClick={() => setZoom(z => Math.min(3, z + 0.5))}>+</button>
            </div>
          </div>
          <div className="mb-2 flex flex-wrap gap-3 text-[11px] text-muted">
            {(['error', 'warn', 'uncovered', 'ok'] as RowMark[]).filter(m => counts[m]).map(m => (
              <span key={m} className="flex items-center gap-1"><span className="size-2.5 rounded-sm border" style={{ borderColor: MARK_COLOR[m], background: MARK_COLOR[m] + '40' }} />{MARK_LABEL[m]} {counts[m]}</span>))}
          </div>
          <div className="max-h-[calc(100vh-9rem)] overflow-auto rounded-lg">
            <ReceiptImage docs={receipt!.documents} rows={receipt!.rows} pages={receipt!.pages} highlight={highlight} marks={marks} layer={layer} zoom={zoom} onRowClick={onRowClick} />
          </div>
        </div>
      )}

      <div className="min-w-0 space-y-3">
        {aside}
        <div className="card space-y-4">
          <HeaderFields draft={draft} set={(k, v) => setDraft(d => ({ ...d, [k]: v }))} />
          {receipt && <ProblemList problems={problems} active={activeProblem} onPick={pick} onAdopt={adopt} />}
        </div>
        <div className="card !px-3">
          <LineTable draft={draft} setDraft={setDraft} items={items} issues={issues} selected={selLine} onSelect={selectLine} onSaved={onSaved} />
          <div className="mt-2 flex flex-wrap gap-2 px-1">
            <button className="btn-light !py-1 text-xs" onClick={() => { setDraft(d => ({ ...d, lines: [...d.lines, emptyLine()] })); selectLine(draft.lines.length) }}>+ Zeile</button>
            <button className="btn-light !py-1 text-xs" onClick={() => setDraft(d => ({ ...d, receipt_adjustments: [...d.receipt_adjustments, { raw_text: 'Coupon', amount: null, kind: 'store_coupon', reduces_vat_base: null, vat_code: null, candidate_article: null, source_rows: [] }] }))}>+ Rabatt auf den Bon</button>
          </div>
        </div>
        <div className="sticky bottom-20 md:bottom-3 z-10 flex flex-wrap items-center gap-3 rounded-2xl border border-line bg-[#0f1523]/95 px-4 py-3 shadow-2xl shadow-black/50 backdrop-blur">
          <div className="text-sm">
            <span className="text-muted">Positionen </span><b>{eur(sum)}</b>
            <span className="text-muted"> · Summe </span><b>{eur(draft.total)}</b>
            {diff !== null && (Math.abs(diff) < 0.005
              ? <span className="ml-2 badge bg-emerald-400/15 text-emerald-300">✓ passt</span>
              : <span className="ml-2 badge bg-rose-400/15 text-rose-300">Differenz {eur(diff)}</span>)}
          </div>
          {error && <span className="text-xs text-rose-300">{error}</span>}
          <div className="ml-auto flex gap-2">
            {dirty && <button className="btn-light" onClick={() => setDraft(start)}>Verwerfen</button>}
            <button className="btn" disabled={busy} onClick={() => void save()}>{busy ? 'Speichert…' : saveLabel}</button>
          </div>
        </div>
      </div>
    </div>
  )
}
