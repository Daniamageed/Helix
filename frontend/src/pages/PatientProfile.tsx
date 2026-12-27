import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import { ErrorNote, Field, Loading, PageShell, SavedNote, errorText } from '../components/ui'
import { useLanguage } from '../i18n'
import type { CareLink, HealthProfile } from '../types'

function CareTeam() {
  const { t } = useLanguage()
  const [links, setLinks] = useState<CareLink[]>([])
  const [email, setEmail] = useState('')
  const [error, setError] = useState('')
  const run = async (action: Promise<CareLink[]>) => {
    setError('')
    try {
      setLinks(await action)
      setEmail('')
    } catch (e) {
      setError(errorText(e))
    }
  }
  useEffect(() => { api.careLinks().then(setLinks).catch(() => undefined) }, [])
  return (
    <section className="panel mt-6">
      <h2 className="text-lg font-bold">{t('Share with your doctor or nurse')}</h2>
      <p className="mb-4 mt-1 text-ink-soft">{t('They can see this health profile and your dose record, and cannot change anything. Remove them at any time.')}</p>
      {links.length > 0 && (
        <ul className="mb-4 divide-y divide-line">
          {links.map((c) => (
            <li key={c.id} className="flex items-center justify-between gap-3 py-1">
              <span dir="ltr" className="min-w-0 truncate">{c.email}</span>
              <button className="btn-quiet !text-clay" onClick={() => void run(api.removeCareLink(c.id))}>{t('Remove')}</button>
            </li>
          ))}
        </ul>
      )}
      <form className="flex max-w-lg flex-wrap gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); void run(api.addCareLink(email)) }}>
        <input className="input min-w-0 flex-1" type="email" dir="ltr" required aria-label={t("Doctor or nurse's email")} placeholder={t("Doctor or nurse's email")} value={email} onChange={(e) => setEmail(e.target.value)} />
        <button className="btn-secondary">{t('Give access')}</button>
      </form>
      <ErrorNote message={error} />
    </section>
  )
}

export default function PatientProfile() {
  const { t } = useLanguage()
  const [form, setForm] = useState<HealthProfile | null>(null)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { api.profile().then(setForm).catch((e: unknown) => setError(errorText(e))) }, [])
  const set = (patch: Partial<HealthProfile>) => { setSaved(false); setForm((f) => f && { ...f, ...patch }) }
  const number = (v: string) => (v === '' ? null : Number(v))

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!form) return
    setSaving(true)
    setError('')
    try {
      setForm(await api.saveProfile(form))
      setSaved(true)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <PageShell title={t('Your health profile')} intro={t('Your medicines are checked against this information. You can leave anything blank.')}>
      {!form ? <><ErrorNote message={error} />{!error && <Loading />}</> : (
        <form onSubmit={submit} className="panel space-y-5">
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label={t('Age')}><input type="number" className="input" min={0} max={120} value={form.age ?? ''} onChange={(e) => set({ age: number(e.target.value) })} /></Field>
            <Field label={t('Sex')}>
              <select className="input" value={form.sex ?? ''} onChange={(e) => set({ sex: e.target.value || null })}>
                <option value="">{t('Prefer not to say')}</option>
                <option value="F">{t('Female')}</option>
                <option value="M">{t('Male')}</option>
              </select>
            </Field>
            <Field label={t('Weight (kg)')}><input type="number" className="input" min={0.5} max={500} step={0.1} value={form.weight_kg ?? ''} onChange={(e) => set({ weight_kg: number(e.target.value) })} /></Field>
          </div>
          <Field label={t('Health conditions')} hint={t('Separate with commas.')}><textarea className="input min-h-20" dir="auto" maxLength={2000} value={form.conditions} onChange={(e) => set({ conditions: e.target.value })} /></Field>
          <Field label={t('Allergies')} hint={t('Medicines or foods you react to. Separate with commas.')}><input className="input" dir="auto" maxLength={2000} value={form.allergies} onChange={(e) => set({ allergies: e.target.value })} /></Field>
          <Field label={t('Other medicines you take')} hint={t('Including ones not added here.')}><input className="input" dir="auto" maxLength={2000} value={form.other_meds} onChange={(e) => set({ other_meds: e.target.value })} /></Field>
          <label className="flex items-start gap-3 rounded-lg bg-paper p-4 text-sm">
            <input type="checkbox" className="mt-1 size-5 shrink-0 accent-sage-deep" checked={form.ai_consent} onChange={(e) => set({ ai_consent: e.target.checked })} />
            <span>{t('Share this profile, without my name or email, with Google Gemini when it checks my medicines and answers my questions. Without this, only my medicine details and my questions are sent.')}</span>
          </label>
          <ErrorNote message={error} />
          <div className="flex items-center gap-4">
            <button className="btn-primary" disabled={saving}>{t(saving ? 'Saving…' : 'Save profile')}</button>
            <SavedNote show={saved} />
          </div>
        </form>
      )}
      <CareTeam />
    </PageShell>
  )
}
