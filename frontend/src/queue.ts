// Upload queue in IndexedDB: photos survive closing the app and are sent when the server is reachable
// (home network only; no service worker over plain HTTP -> only while the app is open).
import { createStore, del, entries, set } from 'idb-keyval'
import { api } from './api'

const store = createStore('expense-tracker', 'upload-queue')
export type Queued = { id: string; files: File[]; added: number; error?: string }

export async function enqueue(files: File[]) {
  const id = `${Date.now()}-${Math.random().toString(36).slice(2)}`
  await set(id, { id, files, added: Date.now() } satisfies Queued, store)
  notify()
  void flush()
}

export async function list(): Promise<Queued[]> {
  return (await entries<string, Queued>(store)).map(([, v]) => v).sort((a, b) => a.added - b.added)
}

export async function remove(id: string) { await del(id, store); notify() }

let running = false
export async function flush() {
  if (running) return
  running = true
  try {
    for (const q of await list()) {
      try {
        await api.upload(q.files)
        await del(q.id, store)
      } catch (e) {
        const msg = String(e)
        if (msg.startsWith('Error: 400')) { await set(q.id, { ...q, error: msg }, store) }  // permanent: keep + show
        else break                                                                      // offline: retry later
      }
      notify()
    }
  } finally { running = false; notify() }
}

const listeners = new Set<() => void>()
export function subscribe(fn: () => void) { listeners.add(fn); return () => { listeners.delete(fn) } }
function notify() { listeners.forEach(f => f()) }

if (typeof window !== 'undefined') {
  window.addEventListener('online', () => void flush())
  document.addEventListener('visibilitychange', () => document.visibilityState === 'visible' && void flush())
  setInterval(() => void flush(), 30000)
}
