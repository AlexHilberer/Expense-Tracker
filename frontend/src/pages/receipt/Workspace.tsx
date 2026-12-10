// Review workspace: photo with problem layers and the editable receipt, linked both ways. Small screens switch
// between lines (cards + edit sheet) and photo; large screens show both side by side.
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, eur, type Receipt, type ReceiptJson, type Validation } from '../../api'
import { Icon } from '../../components/Icon'
import { MARK_COLOR, MARK_LABEL, ReceiptImage, type Layer, type RowMark } from '../../components/ReceiptImage'
import { LineCards } from './LineCards'
import { LineSheet } from './LineSheet'
import { LineTable } from './LineTable'
import { HeaderFields, ProblemList } from './Panels'
import { analyse, draftSum, emptyLine, lineFromRow, lineRows, type Problem } from './problems'

type Line = ReceiptJson['lines'][number]
const LAYERS: [Layer, string][] = [['problems', 'Probleme'], ['all', 'Alle'], ['none', 'Aus']]
const small = () => window.matchMedia('(max-width: 1023px)').matches

function withItemIds(json: ReceiptJson, r?: Receipt): ReceiptJson {
  return { ...json, lines: json.lines.map((l, i) => ({ ...l, _item: r?.items[i]?.id })) }
}
const clean = (d: ReceiptJson): ReceiptJson => ({ ...d, lines: d.lines.map(({ _item, ...l }: Line) => l) })

export function Workspace({ receipt, initial, onSave, onSaved, saveLabel = 'Speichern', confirmLabel, aside }: {
  receipt?: Receipt; initial: ReceiptJson; onSave: (d: ReceiptJson, dirty: boolean) => Promise<void>; onSaved?: (r: Receipt) => void
  saveLabel?: string; confirmLabel?: string; aside?: ReactNode
}) {
  const start = useMemo(() => withItemIds(initial, receipt), [initial, receipt])
  const [draft, setDraft] = useState<ReceiptJson>(start)
  const [validation, setValidation] = useState<Validation | null>(receipt?.validation ?? null)
  const [selLine, setSelLine] = useState<number | null>(null)
  const [selRow, setSelRow] = useState<string | null>(null)
  const [activeProblem, setActiveProblem] = useState<string | null>(null)
  const [layer, setLayer] = useState<Layer>('problems')
  const [zoom, setZoom] = useState(1)
  const [tab, setTab] = useState<'lines' | 'photo'>('lines')
  const [sheet, setSheet] = useState<number | null>(null)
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
  const pick = (p: Problem) => {
    setActiveProblem(p.key)
    if (p.line !== undefined) { selectLine(p.line); if (small()) setSheet(p.line) }
    else if (p.row) { setSelLine(null); setSelRow(p.row); if (small()) setTab('photo') }
  }
  const setLine = (i: number, patch: Record<string, unknown>) => setDraft(d => ({ ...d, lines: d.lines.map((l, j) => (j === i ? { ...l, ...patch } : l)) }))
  const addLine = () => { setDraft(d => ({ ...d, lines: [...d.lines, emptyLine()] })); selectLine(draft.lines.length); if (small()) setSheet(draft.lines.length) }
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
    try { await onSave(clean(draft), dirty) } catch { setError('Speichern fehlgeschlagen') } finally { setBusy(false) }
  }

  const hasImage = !!receipt?.documents.length
  const hasBoxes = !!receipt?.rows?.some(r => r.polygons.length)   // text-layer PDFs have no boxes to mark
  const primary = dirty ? saveLabel : confirmLabel
  const balanced = diff !== null && Math.abs(diff) < 0.005
  return (
    <div className={`grid gap-4 ${hasImage ? 'lg:grid-cols-[minmax(0,4fr)_minmax(0,9fr)]' : ''}`}>
      {hasImage && (
        <div className="seg w-full lg:hidden">
          <button className="flex-1 gap-1" aria-pressed={tab === 'lines'} onClick={() => setTab('lines')}><Icon name="list" className="inline size-4" /> Positionen</button>
          <button className="flex-1 gap-1" aria-pressed={tab === 'photo'} onClick={() => setTab('photo')}><Icon name="image" className="inline size-4" /> Foto</button>
        </div>)}
      {hasImage && (
        <div className={`card !p-3 lg:sticky lg:top-4 lg:block lg:self-start ${tab === 'photo' ? '' : 'hidden'}`}>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            {hasBoxes && <div className="seg !p-0.5 text-xs">{LAYERS.map(([k, l]) => <button key={k} className="!px-2 !py-0.5 !text-xs" aria-pressed={layer === k} onClick={() => setLayer(k)}>{l}</button>)}</div>}
            <div className="ml-auto flex items-center gap-1">
              <button className="btn-light !px-2" aria-label="Verkleinern" disabled={zoom <= 1} onClick={() => setZoom(z => Math.max(1, z - 0.5))}><Icon name="minus" /></button>
              <span className="w-10 text-center text-xs text-muted">{zoom * 100} %</span>
              <button className="btn-light !px-2" aria-label="Vergrößern" disabled={zoom >= 3} onClick={() => setZoom(z => Math.min(3, z + 0.5))}><Icon name="plus" /></button>
            </div>
          </div>
          {hasBoxes && <div className="mb-2 flex flex-wrap gap-3 text-[11px] text-muted">
            {(['error', 'warn', 'uncovered', 'ok'] as RowMark[]).filter(m => counts[m]).map(m => (
              <span key={m} className="flex items-center gap-1"><span className="size-2.5 rounded-sm border" style={{ borderColor: MARK_COLOR[m], background: MARK_COLOR[m] + '40' }} />{MARK_LABEL[m]} {counts[m]}</span>))}
          </div>}
          <div className="max-h-[calc(100vh-12rem)] overflow-auto rounded-lg">
            <ReceiptImage docs={receipt!.documents} rows={receipt!.rows} pages={receipt!.pages} highlight={highlight} marks={marks} layer={layer} zoom={zoom} onRowClick={onRowClick} />
          </div>
        </div>
      )}

      <div className={`min-w-0 space-y-3 lg:block ${tab === 'lines' ? '' : 'hidden'}`}>
        {aside}
        <div className="card space-y-4">
          <HeaderFields draft={draft} set={(k, v) => setDraft(d => ({ ...d, [k]: v }))} />
          {receipt && <ProblemList problems={problems} active={activeProblem} onPick={pick} onAdopt={adopt} />}
        </div>
        <div className="card !px-3">
          <div className="hidden md:block">
            <LineTable draft={draft} setDraft={setDraft} items={items} issues={issues} selected={selLine} onSelect={selectLine} onSaved={onSaved} />
          </div>
          <div className="md:hidden">
            <LineCards draft={draft} setDraft={setDraft} items={items} issues={issues} selected={selLine} onOpen={i => { selectLine(i); setSheet(i) }} onSaved={onSaved} />
          </div>
          <div className="mt-3 flex flex-wrap gap-2 px-1">
            <button className="btn-light gap-1 text-xs" onClick={addLine}><Icon name="plus" />Zeile</button>
            <button className="btn-light gap-1 text-xs" onClick={() => setDraft(d => ({ ...d, receipt_adjustments: [...d.receipt_adjustments, { raw_text: 'Coupon', amount: null, kind: 'store_coupon', reduces_vat_base: null, vat_code: null, candidate_article: null, source_rows: [] }] }))}>
              <Icon name="plus" />Bon-Rabatt</button>
          </div>
        </div>
      </div>

      <div className="sticky bottom-[4.75rem] z-10 flex items-center gap-2 rounded-2xl border border-line bg-[#0f1523] px-3 py-2.5 shadow-2xl shadow-black/50 md:bottom-3 lg:col-span-full">
        <div className="min-w-0 text-sm">
          <div className="flex items-center gap-1.5">
            <span className="text-muted">Σ</span><b className="tabular-nums">{eur(sum)}</b>
            {diff !== null && (balanced
              ? <Icon name="check" className="size-4 text-emerald-300" />
              : <span className="badge bg-rose-400/15 text-rose-300">Δ {eur(diff)}</span>)}
          </div>
          {error && <div className="text-xs text-rose-300">{error}</div>}
        </div>
        <div className="ml-auto flex gap-2">
          {dirty && <button className="btn-light !px-2.5" aria-label="Änderungen verwerfen" onClick={() => confirm('Änderungen verwerfen?') && setDraft(start)}><Icon name="refresh" /></button>}
          {primary && <button className="btn gap-1 !px-5" disabled={busy} onClick={() => void save()}>
            {busy ? <Icon name="spinner" /> : <Icon name="check" />}{primary}</button>}
        </div>
      </div>

      {sheet !== null && draft.lines[sheet] && (
        <LineSheet line={draft.lines[sheet]} item={items[sheet]} issues={issues.get(sheet) ?? []}
                   changed={!!items[sheet] && items[sheet]!.raw_text !== draft.lines[sheet].raw_text}
                   onChange={patch => setLine(sheet, patch)} onSaved={onSaved} onClose={() => setSheet(null)}
                   onDelete={() => { setDraft(d => ({ ...d, lines: d.lines.filter((_, j) => j !== sheet) })); setSheet(null); selectLine(null) }}
                   onShowPhoto={hasImage ? () => { setSheet(null); setTab('photo') } : undefined} />)}
    </div>
  )
}
