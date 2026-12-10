import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { useModal } from './useModal'
import { api, type AssistantContext, type Proposal } from '../api'
import { Icon, type IconName } from './Icon'
import { toast, toastError } from './Toast'

// Catalog chat: full screen on phones, side panel from md. Proposals are only applied on "Übernehmen".
type Open = { context: AssistantContext; title: string; store?: string | null }   // store: line's chain, for 'merken'
type Turn = { role: 'user' | 'assistant'; content: string; steps?: string[]; proposals?: Proposal[]; state?: 'open' | 'applied' | 'dropped'; remember?: boolean }

let current: Open | null = null
const listeners = new Set<() => void>()
const emit = () => listeners.forEach(l => l())
export function openAssistant(context: AssistantContext, title: string, store?: string | null) { current = { context, title, store }; emit() }
const close = () => { current = null; emit() }

const LOOK: Record<Proposal['type'], IconName> = { create_category: 'plus', assign_item: 'tag', edit_product: 'edit', rename_category: 'edit' }
const STARTERS: Record<string, string[]> = {
  item: ['Was ist das genau?', 'Passt die Kategorie?'],
  product: ['Passt die Kategorie?', 'Gibt es das doppelt?'],
  none: ['Welche Kategorie fehlt?', 'Wo gehört Hafermilch hin?'],
}

// The model only sees text: proposals and what became of them travel along as a short note.
const forModel = (t: Turn) => t.proposals?.length
  ? `${t.content}\n[Vorschläge ${t.state === 'applied' ? 'übernommen' : t.state === 'dropped' ? 'verworfen' : 'offen'}: ${t.proposals.map(p => p.label).join('; ')}]`
  : t.content

export function AssistantPanel() {
  const open = useSyncExternalStore(f => { listeners.add(f); return () => listeners.delete(f) }, () => current)
  return open ? <Chat key={JSON.stringify(open.context)} open={open} /> : null
}

function Chat({ open }: { open: Open }) {
  const qc = useQueryClient()
  const [turns, setTurns] = useState<Turn[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const end = useRef<HTMLDivElement>(null)
  const kind = open.context.item_id ? 'item' : open.context.product_id ? 'product' : 'none'

  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [turns, busy])
  useModal(close)

  const send = async (message: string) => {
    if (!message.trim() || busy) return
    const next: Turn[] = [...turns.map(t => t.state === 'open' ? { ...t, state: 'dropped' as const } : t), { role: 'user', content: message.trim() }]
    setTurns(next); setText(''); setBusy(true)
    try {
      const res = await api.assistant(next.map(t => ({ role: t.role, content: forModel(t) })), open.context)
      setTurns(t => [...t, { role: 'assistant', content: res.reply || 'Fertig.', steps: res.usage.steps, proposals: res.proposals, state: res.proposals.length ? 'open' : undefined }])
    } catch (e) {
      toastError(e)
      setTurns(t => [...t, { role: 'assistant', content: 'Das hat nicht geklappt. Versuch es bitte noch einmal.' }])
    } finally { setBusy(false) }
  }

  const canRemember = (t: Turn) => !!open.store && !!open.context.item_id
    && !!t.proposals?.some(p => p.type === 'assign_item' || (p.type === 'edit_product' && p.name))
  const apply = (i: number) => void api.assistantApply(turns[i].proposals!, turns[i].remember ? open.context.item_id : undefined).then(() => {
    setTurns(t => t.map((x, k) => k === i ? { ...x, state: 'applied' } : x))
    toast('Übernommen', { kind: 'ok' })
    void qc.invalidateQueries()
  }, toastError)
  const drop = (i: number) => setTurns(t => t.map((x, k) => k === i ? { ...x, state: 'dropped' } : x))

  return (
    <div className="fixed inset-0 z-[45] flex md:justify-end md:bg-black/40" onClick={close}>
      <section role="dialog" aria-label="Assistent" onClick={e => e.stopPropagation()}
               className="flex h-dvh w-full flex-col bg-surface md:w-[26rem] md:border-l md:border-line">
        <header className="flex items-center gap-2 border-b border-line px-3 py-2">
          <Icon name="sparkles" className="size-5 text-violet-300" />
          <div className="min-w-0 flex-1">
            <div className="font-semibold">Assistent</div>
            <div className="break-words text-xs text-muted [overflow-wrap:anywhere]">{open.title}</div>
          </div>
          <button className="btn-light min-h-9 !px-2.5" aria-label="Schließen" onClick={close}><Icon name="close" /></button>
        </header>

        <div className="flex-1 space-y-3 overflow-y-auto overscroll-contain p-3">
          {!turns.length && (
            <div className="space-y-3 py-4 text-center">
              <p className="text-sm text-muted">{kind === 'none' ? 'Frag mich zum Katalog: Produkte, Kategorien, Lücken.' : 'Sag mir, was das ist. Ich schlage Produkt und Kategorie vor.'}</p>
              <div className="flex flex-wrap justify-center gap-2">
                {STARTERS[kind].map(s => <button key={s} className="btn-light min-h-9 text-sm" onClick={() => void send(s)}>{s}</button>)}
              </div>
            </div>)}
          {turns.map((t, i) => (
            <div key={i} className={t.role === 'user' ? 'flex justify-end' : 'space-y-2'}>
              {!!t.steps?.length && (
                <ul aria-label="Nachgeschaut" className="flex flex-wrap gap-1 text-xs text-muted">
                  {t.steps.map((step, k) => (
                    <li key={k} className="flex items-center gap-1 rounded-full border border-line px-2 py-0.5 break-words [overflow-wrap:anywhere]">
                      <Icon name={step.startsWith('Suche') ? 'search' : step.startsWith('Gliederung') ? 'list' : 'tag'} className="size-3 shrink-0" />{step}
                    </li>))}
                </ul>)}
              <p className={`max-w-[85%] whitespace-pre-wrap break-words rounded-2xl px-3 py-2 text-sm ${t.role === 'user' ? 'bg-violet-500/25 text-ink' : 'bg-white/5 text-ink'}`}>
                {t.content}</p>
              {!!t.proposals?.length && (
                <div className={`rounded-xl border p-2 ${t.state === 'applied' ? 'border-emerald-400/30' : 'border-line'} ${t.state === 'dropped' ? 'opacity-50' : ''}`}>
                  <ul className="space-y-1.5">
                    {t.proposals.map((p, k) => (
                      <li key={k} className="flex items-start gap-2 text-sm">
                        <Icon name={LOOK[p.type]} className="mt-0.5 text-violet-300" />
                        <span className="min-w-0 flex-1 break-words">{p.label}</span>
                      </li>))}
                  </ul>
                  {t.state === 'open' && canRemember(t) && (
                    <label className="mt-2 flex items-center gap-2 text-sm text-muted">
                      <input type="checkbox" className="size-4 accent-violet-500" checked={!!t.remember}
                             onChange={e => setTurns(ts => ts.map((x, k) => k === i ? { ...x, remember: e.target.checked } : x))} />
                      Bei {open.store} merken, nicht mehr fragen
                    </label>)}
                  {t.state === 'open' && (
                    <div className="mt-2 flex gap-2">
                      <button className="btn min-h-9 flex-1 gap-1" onClick={() => apply(i)}><Icon name="check" />Übernehmen</button>
                      <button className="btn-light min-h-9" onClick={() => drop(i)}>Verwerfen</button>
                    </div>)}
                  {t.state === 'applied' && <p className="mt-2 flex items-center gap-1 text-xs text-emerald-300"><Icon name="check" className="size-3" />Übernommen</p>}
                  {t.state === 'dropped' && <p className="mt-2 text-xs text-faint">Verworfen</p>}
                </div>)}
            </div>))}
          {busy && <p className="flex items-center gap-2 text-sm text-muted"><Icon name="spinner" />Denkt nach…</p>}
          <div ref={end} />
        </div>

        <form className="flex items-end gap-2 border-t border-line p-2 pb-[max(0.5rem,env(safe-area-inset-bottom))]"
              onSubmit={e => { e.preventDefault(); void send(text) }}>
          <textarea className="input max-h-32 min-h-10 flex-1 resize-none" rows={1} value={text} aria-label="Nachricht an den Assistenten"
                    placeholder="z. B. Das ist Kürbispüree" enterKeyHint="send"
                    onChange={e => setText(e.target.value)}
                    onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send(text) } }} />
          <button className="btn min-h-10 !px-3" aria-label="Senden" disabled={!text.trim() || busy}><Icon name="arrow" /></button>
        </form>
      </section>
    </div>
  )
}
