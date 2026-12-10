import { Icon } from './Icon'

/** Small portrait preview of a receipt; a file icon when there is no image. */
export function Thumb({ src }: { src: string | null }) {
  return src ? <img src={src} alt="" loading="lazy" onError={e => { e.currentTarget.style.visibility = 'hidden' }}
                    className="h-12 w-9 shrink-0 rounded-md bg-white/5 object-cover object-top" />
             : <span className="grid h-12 w-9 shrink-0 place-items-center rounded-md bg-white/5 text-faint"><Icon name="file" /></span>
}
