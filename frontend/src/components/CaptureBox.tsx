// The one-tap way in: photograph (or pick) a receipt and upload it. Progress is shown by ProcessingQueue.
import { useEffect, useMemo, useState } from 'react'
import { enqueue } from '../queue'
import { Hint } from './Hint'
import { Icon } from './Icon'
import { toast } from './Toast'

export function CaptureBox() {
  const [files, setFiles] = useState<File[]>([])
  const [dragging, setDragging] = useState(false)
  const previews = useMemo(() => files.map(f => ({ f, url: f.type.startsWith('image/') ? URL.createObjectURL(f) : null })), [files])
  useEffect(() => () => previews.forEach(p => p.url && URL.revokeObjectURL(p.url)), [previews])
  const add = (list: FileList | null) => list && setFiles(c => [...c, ...Array.from(list)])
  const send = async () => {
    await enqueue(files)
    setFiles([])
    toast('Beleg wird verarbeitet')
  }
  const drop = (e: React.DragEvent) => { e.preventDefault(); setDragging(false); add(e.dataTransfer.files) }
  const picker = (camera: boolean) => (
    <input type="file" className="hidden" multiple={!camera} accept={camera ? 'image/*' : 'image/*,application/pdf'}
           capture={camera ? 'environment' : undefined} onChange={e => { add(e.target.files); e.target.value = '' }} />
  )
  return (
    <div className="card relative overflow-hidden ring-1 ring-violet-400/25">
      <div className="pointer-events-none absolute -top-24 left-1/2 size-72 -translate-x-1/2 rounded-full" style={{ background: 'radial-gradient(closest-side, rgb(124 58 237 / 0.22), transparent)' }} />
      <div className="relative">
        {files.length === 0 ? (
          <div onDragOver={e => { e.preventDefault(); setDragging(true) }} onDragLeave={() => setDragging(false)} onDrop={drop}
               className={`flex flex-col items-center gap-3 rounded-2xl px-2 py-3 text-center transition-colors pointer-fine:border-2 pointer-fine:border-dashed pointer-fine:py-8 ${
                 dragging ? 'border-cyan-300 bg-cyan-400/10' : 'border-line'}`}>
            <label className="btn w-full cursor-pointer gap-3 !py-4 !text-base sm:w-auto sm:!px-10">
              <Icon name="capture" className="size-6" />Beleg fotografieren{picker(true)}
            </label>
            <div className="flex items-center gap-1 text-sm text-muted">
              <span className="hidden pointer-fine:inline">{dragging ? 'Loslassen' : 'Hierher ziehen oder'}</span>
              <label className="link flex cursor-pointer items-center gap-1"><Icon name="file" />Datei wählen{picker(false)}</label>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex justify-center gap-2 overflow-x-auto pb-1">
              {previews.map(({ f, url }, i) => (
                <div key={i} className="relative shrink-0">
                  {url ? <img src={url} className="h-28 rounded-lg border border-line" alt={f.name} />
                       : <div className="grid h-28 w-20 place-items-center rounded-lg border border-line p-1 text-center text-xs"><Icon name="file" className="size-6" />PDF</div>}
                  <button className="absolute right-1 top-1 grid size-7 place-items-center rounded-full bg-black/70 text-white" aria-label="Entfernen"
                          onClick={() => setFiles(c => c.filter((_, k) => k !== i))}><Icon name="close" /></button>
                </div>))}
              <label className="grid h-28 w-20 shrink-0 cursor-pointer place-items-center rounded-lg border border-dashed border-line text-center text-xs text-muted hover:text-ink">
                <span className="flex flex-col items-center gap-1"><Icon name="plus" className="size-5" />Foto</span>{picker(true)}
              </label>
            </div>
            <p className="flex items-center justify-center gap-1 text-xs text-muted">
              Langer Bon? <Hint text="Mehrere Fotos von oben nach unten aufnehmen – sie werden ein Beleg. Mehrere Bons auf einem Foto werden automatisch getrennt." />
            </p>
            <div className="flex justify-center gap-2">
              <button className="btn flex-1 gap-2 !px-8 !py-3 sm:flex-none" onClick={() => void send()}><Icon name="upload" className="size-5" />Hochladen</button>
              <button className="btn-light" aria-label="Abbrechen" onClick={() => setFiles([])}><Icon name="close" className="size-5" /></button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
