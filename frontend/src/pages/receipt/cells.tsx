import { useEffect, useState } from 'react'

const fmt = (v: number | null | undefined, money = false) =>
  v === null || v === undefined ? '' : v.toLocaleString('de-DE', { minimumFractionDigits: money ? 2 : 0, maximumFractionDigits: 3, useGrouping: false })

/** Number input in German notation; keeps what you type until it parses. */
export function NumCell({ value, onChange, className = '', placeholder, label, money = false }: {
  value: number | null | undefined; onChange: (v: number | null) => void; className?: string; placeholder?: string; label: string; money?: boolean
}) {
  const [text, setText] = useState(fmt(value, money))
  const [focused, setFocused] = useState(false)
  useEffect(() => { if (!focused) setText(fmt(value, money)) }, [value, focused, money])
  return (
    <input className={`cell text-right tabular-nums ${className}`} inputMode="decimal" aria-label={label} value={text} placeholder={placeholder}
           onFocus={() => setFocused(true)} onBlur={() => setFocused(false)}
           onChange={e => {
             setText(e.target.value)
             const t = e.target.value.trim().replace(/\./g, '').replace(',', '.')
             if (t === '') onChange(null)
             else if (/^-?\d*\.?\d+$/.test(t)) onChange(Number(t))
           }} />
  )
}

export function TextCell({ value, onChange, className = '', placeholder, label }: {
  value: string | null | undefined; onChange: (v: string) => void; className?: string; placeholder?: string; label: string
}) {
  return <input className={`cell ${className}`} aria-label={label} value={value ?? ''} placeholder={placeholder} onChange={e => onChange(e.target.value)} />
}
