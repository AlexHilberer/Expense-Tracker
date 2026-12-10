// Extraction debug view: photo + OCR rows + result + checks + pipeline trace + prompt
// + second opinion. Everything is linked: click a row, a box or a result line to highlight its source rows.
import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from '@tanstack/react-router'
import { useState } from 'react'
import { api, type ReceiptJson, type Run, type Validation } from '../api'
import { ReceiptImage } from '../components/ReceiptImage'

const SEG = ['border-blue-600', 'border-amber-600', 'border-emerald-600', 'border-purple-600']

function Checks({ v }: { v?: Validation | null }) {
  if (!v) return null
  return <ul className="text-xs space-y-0.5">{v.checks.map(c => (
    <li key={c.check}>{c.status === 'pass' ? '✅' : c.status === 'fail' ? '❌' : '➖'} <b>{c.check}</b> <span className="text-muted">{c.detail}</span></li>))}</ul>
}

function Result({ r, onRows, compare }: { r: ReceiptJson; onRows: (ids: string[]) => void; compare?: ReceiptJson }) {
  const other = new Set((compare?.lines ?? []).map(l => `${l.raw_text}|${l.line_total}`))
  return (
    <div className="text-xs">
      <p className="mb-1"><b>{r.store_chain}</b> {r.store_address} · {r.date} {r.time} · Summe <b>{r.total}</b> {r.currency}
        {r.tse?.transaction_number && <> · TSE {r.tse.till_serial}/{r.tse.transaction_number}</>}</p>
      <table className="tbl"><tbody>
        {r.lines.map((l, i) => {
          const diff = compare && !other.has(`${l.raw_text}|${l.line_total}`)
          return [
            <tr key={i} className={`cursor-pointer hover:bg-cyan-400/10 ${diff ? 'bg-rose-500/10' : ''}`}
                onClick={() => onRows([...l.source_rows, ...l.discounts.flatMap((d: any) => d.source_rows)])}>
              <td className="text-faint">{l.type !== 'product' ? l.type : ''}</td><td>{l.raw_text}</td>
              <td>{l.quantity && l.quantity !== 1 ? `${l.quantity}${l.unit ?? ''}×${l.unit_price}` : ''}</td>
              <td className="text-right">{l.line_total}</td><td>{l.vat_code}</td><td className="text-faint">{l.source_rows.join(',')}</td>
            </tr>,
            ...l.discounts.map((d: any, k: number) => (
              <tr key={`${i}-${k}`} className="text-emerald-300 cursor-pointer" onClick={() => onRows(d.source_rows)}>
                <td /><td className="pl-4">↳ {d.raw_text} ({d.kind}{d.already_included ? ', enthalten' : ''})</td><td /><td className="text-right">{d.amount}</td><td /><td className="text-faint">{d.source_rows.join(',')}</td>
              </tr>)),
          ]
        })}
        {r.receipt_adjustments.map((a, i) => (
          <tr key={`a${i}`} className="text-violet-300 cursor-pointer" onClick={() => onRows(a.source_rows)}>
            <td>Bon</td><td>{a.raw_text} ({a.kind}, MwSt.-Basis reduziert: {String(a.reduces_vat_base)})</td><td /><td className="text-right">{a.amount}</td><td>{a.vat_code}</td><td className="text-faint">{a.source_rows.join(',')}</td>
          </tr>))}
      </tbody></table>
      <p className="mt-1 text-muted">MwSt.: {JSON.stringify(r.vat)}</p>
      {r.notes && <p className="mt-1 text-muted">Notizen: {r.notes}</p>}
    </div>
  )
}

const MARKET_HOW: Record<string, string> = {
  known: 'Filiale schon bekannt', sibling: 'wie gleiche Kette/Name', profile: 'Store-Profil', llm: 'LLM: bekannter Markt', llm_new: 'LLM: neuer Markt', name: 'nach gedrucktem Namen',
}

function Trace({ run }: { run: Run }) {
  const t = run.trace, u = run.usage
  return (
    <div className="text-xs space-y-1">
      <p>Weg <b>{run.method}</b> · Markt <b>{t.chain ?? 'unbekannt'}</b> (erkannt über {t.detected_by ?? '–'}) · Profil v{t.profile_version ?? '–'}</p>
      {t.market && <p>Markt-Tabelle: <b>{t.market.market}</b> ({MARKET_HOW[t.market.how] ?? t.market.how})</p>}
      <p>Genutzte Lernbeispiele: {t.examples.length ? t.examples.map(e => <Link key={e} to="/receipts/$id/debug" params={{ id: String(e) }} className="link mr-1">#{e}</Link>) : 'keine'}</p>
      <p>Modell {u.model} · Tokens rein {u.input_tokens} (cached {u.cached_input_tokens}) / raus {u.output_tokens} (reasoning {u.reasoning_tokens}) · {run.seconds}s · {new Date(run.created_at).toLocaleString('de-DE')}</p>
      {t.matching && <p>Produktzuordnung: {t.matching.alias} per Alias, {t.matching.llm} per LLM, {t.matching.review} unsicher{t.matching.usage && ` · tokens ${t.matching.usage.input_tokens}/${t.matching.usage.output_tokens}`}</p>}
      {!!t.matching?.explored?.length && <p className="[overflow-wrap:anywhere]">Katalog erkundet ({t.matching.usage?.rounds} Runden): {t.matching.explored.map((e: any) => e.tool === 'search' ? `suche „${e.query}“` : `${e.tool === 'outline' ? 'Gliederung' : 'Produkte'} ${e.category_id || 'Start'}`).join(' · ')}</p>}
      {!!t.matching?.new_categories?.length && <p>Neue Kategorien: {t.matching.new_categories.map((c: any) => c.id ? `${c.name} (${c.parent_id})` : `abgelehnt „${c.refused.name}“: ${c.reason}`).join(' · ')}</p>}
      <details><summary className="cursor-pointer">Prompt ({run.instructions?.length ?? 0} Zeichen)</summary><pre className="whitespace-pre-wrap bg-black/30 p-2 mt-1 max-h-96 overflow-auto">{run.instructions}</pre></details>
    </div>
  )
}

export function Debug() {
  const { id } = useParams({ from: '/receipts/$id/debug' })
  const q = useQuery({ queryKey: ['debug', Number(id)], queryFn: () => api.debug(Number(id)) })
  const [hl, setHl] = useState<string[]>([])
  const [runIdx, setRunIdx] = useState(0)
  const [showAll, setShowAll] = useState(true)
  const d = q.data
  if (!d) return <p>{q.error ? String(q.error) : 'Lädt…'}</p>
  const run = d.runs[runIdx]
  const so = run?.second_opinion
  const rowSet = new Set(hl)
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-2xl md:text-3xl font-semibold tracking-tight">Debug · Beleg #{d.receipt_id}</h1>
        <Link to="/receipts/$id" params={{ id }} className="link text-sm">← Beleg</Link>
        {d.runs.length > 1 && <select className="input ml-auto" value={runIdx} onChange={e => setRunIdx(Number(e.target.value))}>
          {d.runs.map((r, i) => <option key={r.id} value={i}>Lauf {r.id} · {new Date(r.created_at).toLocaleString('de-DE')}</option>)}</select>}
        <label className="text-sm ml-auto"><input type="checkbox" checked={showAll} onChange={e => setShowAll(e.target.checked)} /> alle OCR-Boxen zeigen</label>
      </div>
      {!run ? <p className="text-sm">Kein Erkennungslauf (manuell erfasst).</p> : (
        <div className="grid xl:grid-cols-[minmax(0,380px)_minmax(0,360px)_1fr] gap-3">
          <div className="xl:max-h-[90vh] xl:overflow-auto">
            <ReceiptImage docs={d.documents} rows={run.rows} pages={run.pages} highlight={hl} showAll={showAll} onRowClick={r => setHl([r])} />
          </div>
          <div className="card p-2 font-mono text-[11px] xl:max-h-[90vh] overflow-auto">
            {(run.rows ?? []).map(r => (
              <div key={r.id} onClick={() => setHl([r.id])}
                   className={`whitespace-pre cursor-pointer border-l-4 pl-1 ${SEG[(r.segment ?? 0) % SEG.length]} ${rowSet.has(r.id) ? 'bg-cyan-400/25' : 'hover:bg-white/5'}`}>
                <span className="text-faint">{r.id}</span> {r.text}
              </div>))}
          </div>
          <div className="space-y-3 min-w-0">
            <div className="card"><h2 className="card-title mb-1">Pipeline</h2><Trace run={run} /></div>
            <div className="card"><h2 className="card-title mb-1">Prüfungen</h2><Checks v={run.validation} />
              {d.validation && JSON.stringify(d.validation) !== JSON.stringify(run.validation) && <><h3 className="text-xs font-medium mt-2">Nach Korrekturen</h3><Checks v={d.validation} /></>}
            </div>
            <div className="card overflow-x-auto"><h2 className="card-title mb-1">Erkennungsergebnis</h2><Result r={run.result} onRows={setHl} compare={so?.receipt} /></div>
            {so && (
              <div className="card overflow-x-auto border-violet-400/30">
                <h2 className="card-title mb-1">Zweitmeinung ({so.method}{so.seconds ? `, ${so.seconds}s` : ''})</h2>
                {so.error ? <p className="text-sm text-rose-300">{so.error}</p> : <>
                  <Checks v={so.validation} />
                  <p className="text-xs text-muted my-1">Rote Zeilen unterscheiden sich zwischen den beiden Lesungen.</p>
                  <Result r={so.receipt!} onRows={setHl} compare={run.result} /></>}
              </div>)}
            <details className="card"><summary className="cursor-pointer font-medium">Roh-JSON</summary>
              <pre className="text-[11px] whitespace-pre-wrap">{JSON.stringify({ extraction: run.result, current: d.current }, null, 1)}</pre></details>
          </div>
        </div>
      )}
    </div>
  )
}
