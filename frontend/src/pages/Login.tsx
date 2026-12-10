import { Hint } from '../components/Hint'
import { Icon } from '../components/Icon'

export function Login({ failed = false }: { failed?: boolean }) {
  const denied = failed || new URLSearchParams(location.search).has('error')
  return (
    <div className="relative grid min-h-screen place-items-center overflow-hidden p-4">
      <div aria-hidden className="pointer-events-none absolute -top-40 left-1/2 size-[32rem] -translate-x-1/2 rounded-full bg-violet-600/25 blur-3xl" />
      <div aria-hidden className="pointer-events-none absolute -bottom-40 right-0 size-[28rem] rounded-full bg-cyan-500/15 blur-3xl" />
      <main className="card relative w-full max-w-sm !p-8 text-center">
        <div className="mx-auto mb-5 grid size-16 place-items-center rounded-2xl bg-gradient-to-br from-violet-500 to-cyan-400 shadow-lg shadow-violet-700/40">
          <Icon name="overview" className="size-8 text-white" />
        </div>
        <h1 className="text-2xl font-semibold">Ausgaben</h1>
        <p className="mt-1 text-sm text-muted">Haushaltsbuch</p>
        {denied && (
          <p role="alert" className="warn-box mt-6 flex items-center justify-center gap-2 text-sm">
            <Icon name="alert" className="text-amber-300" />Anmeldung fehlgeschlagen
            <Hint text="Bitte erneut versuchen. Klappt es weiter nicht, ist dein Konto evtl. nicht freigegeben." />
          </p>)}
        <a href="/auth/login" className="btn mt-8 flex w-full items-center justify-center py-3 text-base">Mit Authentik anmelden</a>
        <p className="mt-4 text-xs text-faint">Zugriff nur für freigegebene Konten</p>
      </main>
    </div>
  )
}
