import { useState } from 'react'
import type { ReactNode } from 'react'
import { useLanguage } from '../i18n'

export function PageShell({ title, intro, action, children }: { title: string; intro?: string; action?: ReactNode; children: ReactNode }) {
  return (
    <>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
          {intro && <p className="mt-1 max-w-2xl text-ink-soft">{intro}</p>}
        </div>
        {action}
      </div>
      {children}
    </>
  )
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-semibold">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-sm text-ink-soft">{hint}</span>}
    </label>
  )
}

/** A mistyped password at sign-up locks people out, so they can always check what they typed. */
export function PasswordInput({ value, onChange, isNew }: { value: string; onChange: (v: string) => void; isNew?: boolean }) {
  const { t } = useLanguage()
  const [shown, setShown] = useState(false)
  return (
    <span className="relative block" dir="ltr">
      <input className="input !pe-20" type={shown ? 'text' : 'password'} autoComplete={isNew ? 'new-password' : 'current-password'} spellCheck={false} autoCapitalize="none"
        minLength={isNew ? 10 : undefined} maxLength={128} required value={value} onChange={(e) => onChange(e.target.value)} />
      <button type="button" className="absolute inset-y-0 end-0 rounded-lg px-4 text-sm font-semibold text-sage-deep" onClick={() => setShown(!shown)}>{t(shown ? 'Hide' : 'Show')}</button>
    </span>
  )
}

export function ErrorNote({ message }: { message: string }) {
  const { t } = useLanguage()
  if (!message) return null
  return <p role="alert" className="my-3 rounded-lg bg-clay-soft px-3 py-2 text-sm text-clay">{t(message)}</p>
}

export function SavedNote({ show, text = 'Saved.' }: { show: boolean; text?: string }) {
  const { t } = useLanguage()
  return <span role="status" className="text-sm font-semibold text-sage-deep">{show ? t(text) : ''}</span>
}

export function Loading() {
  const { t } = useLanguage()
  return <p className="p-6 text-ink-soft" role="status">{t('Loading…')}</p>
}

export function Toggle({ label, hint, checked, disabled, onChange }: {
  label: string; hint?: string; checked: boolean; disabled?: boolean; onChange: (value: boolean) => void
}) {
  return (
    <label className={`flex items-start justify-between gap-4 ${disabled ? 'opacity-60' : 'cursor-pointer'}`}>
      <span>
        <span className="block font-semibold">{label}</span>
        {hint && <span className="block text-sm text-ink-soft">{hint}</span>}
      </span>
      <input type="checkbox" role="switch" className="peer sr-only" checked={checked} disabled={disabled}
        onChange={(e) => onChange(e.target.checked)} />
      <span aria-hidden="true"
        className="relative mt-0.5 h-6 w-11 shrink-0 rounded-full bg-[#B9C4BC] transition-colors after:absolute after:start-0.5 after:top-0.5 after:size-5 after:rounded-full after:bg-white after:transition-[inset-inline-start] peer-checked:bg-sage-deep peer-checked:after:start-[22px] peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-sage-deep" />
    </label>
  )
}

const doseStyle = {
  taken: 'bg-mist text-sage-deep', missed: 'bg-clay-soft text-clay', pending: 'bg-amber-soft text-amber',
  skipped: 'bg-line text-ink-soft', upcoming: 'bg-teal-soft text-teal',
}
const doseLabel = { taken: 'Taken', missed: 'Missed', pending: 'Due now', skipped: 'Skipped', upcoming: 'Upcoming' }

export function DoseTag({ status }: { status: keyof typeof doseStyle }) {
  const { t } = useLanguage()
  return <span className={`tag ${doseStyle[status]}`}>{t(doseLabel[status])}</span>
}

export const errorText = (e: unknown): string => (e instanceof Error ? e.message : 'Something went wrong')
