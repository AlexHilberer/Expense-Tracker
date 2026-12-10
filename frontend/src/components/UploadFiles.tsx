import type { Upload } from '../api'
import { Hint } from './Hint'
import { Icon } from './Icon'

// Failed uploads keep their files until discarded, so the user can see and save what went wrong.
export function UploadError({ u }: { u: Upload }) {
  if (u.status !== 'failed' && u.status !== 'duplicate_file') return null
  return (
    <span className="inline-flex items-center gap-1 text-xs text-rose-300">
      {u.status === 'failed' ? 'Nicht lesbar' : 'Schon hochgeladen'}
      {u.error && <Hint text={u.error} label="Fehlerdetails" />}
    </span>
  )
}

export function UploadDownloads({ u }: { u: Upload }) {
  return (
    <>
      {u.documents.map((d, i) => (
        <a key={d.id} href={d.url} download={d.filename} className="btn-light !px-2.5"
           aria-label={`${d.filename} herunterladen`}>
          <Icon name="download" />{u.documents.length > 1 && <span className="text-xs tabular-nums">{i + 1}</span>}
        </a>))}
    </>
  )
}
