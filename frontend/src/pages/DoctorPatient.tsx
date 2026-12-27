import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import DoseTable from '../components/DoseTable'
import { ErrorNote, Loading, PageShell, errorText } from '../components/ui'
import { useLanguage } from '../i18n'
import type { ClinicPatient, Dose, Page } from '../types'

const TARGET = 80       // a commonly used adherence target; an indicator, not a clinical judgement

export default function DoctorPatient() {
  const { t } = useLanguage()
  const id = Number(useParams().id)
  const [days, setDays] = useState(7)
  const [patient, setPatient] = useState<ClinicPatient | null>(null)
  const [doses, setDoses] = useState<Page<Dose>>({ items: [], next: null })
  const [error, setError] = useState('')

  useEffect(() => {
    let live = true
    Promise.all([api.clinicPatient(id, days), api.clinicDoses(id, days)])
      .then(([p, d]) => { if (live) { setPatient(p); setDoses(d); setError('') } })
      .catch((e: unknown) => { if (live) setError(errorText(e)) })
    return () => { live = false }
  }, [id, days])

  const more = () => api.clinicDoses(id, days, doses.next)
    .then((d) => setDoses((old) => ({ items: [...old.items, ...d.items], next: d.next }))).catch((e: unknown) => setError(errorText(e)))

  if (!patient) return <PageShell title={t('Patient')}><ErrorNote message={error} />{!error && <Loading />}</PageShell>
  const { profile: p, adherence: { summary: s, by_medicine } } = patient
  const facts: [string, string][] = [
    ['Age', p.age === null ? '' : String(p.age)], ['Sex', p.sex === 'F' ? t('Female') : p.sex === 'M' ? t('Male') : ''],
    ['Weight (kg)', p.weight_kg === null ? '' : String(p.weight_kg)], ['Health conditions', p.conditions], ['Allergies', p.allergies], ['Other medicines', p.other_meds],
  ]
  return (
    <PageShell title={patient.name} intro={t('Times are shown in {zone}.', { zone: patient.timezone })}
      action={<Link to="/doctor" className="btn-secondary">{t('All patients')}</Link>}>
      <ErrorNote message={error} />
      <div className="mb-4 flex gap-1" role="group" aria-label={t('Time range')}>
        {[7, 14, 30].map((n) => <button key={n} aria-pressed={days === n} onClick={() => setDays(n)} className="btn-quiet aria-pressed:bg-mist aria-pressed:text-sage-deep">{t('{n} days', { n })}</button>)}
      </div>
      <section className="grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-3">
        <div className="bg-white p-5"><h2 className="text-sm text-ink-soft">{t('Adherence')}</h2><p className="text-3xl font-bold">{s.rate === null ? '—' : `${s.rate}%`}</p>
          <p className="text-sm text-ink-soft">{s.rate === null ? t('Not enough doses yet') : t(s.rate < TARGET ? 'Below the commonly used {target}% target' : 'At or above the commonly used {target}% target', { target: TARGET })}</p></div>
        <div className="bg-white p-5"><h2 className="text-sm text-ink-soft">{t('Taken')}</h2><p className="text-3xl font-bold">{s.taken}</p></div>
        <div className="bg-white p-5"><h2 className="text-sm text-ink-soft">{t('Missed')}</h2><p className={`text-3xl font-bold ${s.missed ? 'text-clay' : ''}`}>{s.missed}</p></div>
      </section>
      <section className="panel mt-4">
        <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-3">
          {facts.map(([label, value]) => <div key={label}><dt className="text-ink-soft">{t(label)}</dt><dd dir="auto" className="font-semibold">{value || '—'}</dd></div>)}
        </dl>
      </section>
      {by_medicine.length > 0 && (
        <section className="mt-8">
          <h2 className="mb-3 text-lg font-bold">{t('By medicine')}</h2>
          <ul className="space-y-3 rounded-xl border border-line bg-white p-5">
            {by_medicine.map((m) => (
              <li key={m.medicine_id}>
                <div className="flex justify-between gap-3 text-sm"><span className="font-semibold" dir="auto">{m.name}</span><span className="text-ink-soft">{t('{taken} taken, {missed} missed', { taken: m.taken, missed: m.missed })}</span></div>
                <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-line" role="progressbar" aria-label={m.name} aria-valuemin={0} aria-valuemax={100} aria-valuenow={m.rate ?? 0}>
                  <div className="h-full rounded-full bg-sage" style={{ width: `${m.rate ?? 0}%` }} />
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section className="mt-8">
        <h2 className="mb-3 text-lg font-bold">{t('Dose log')}</h2>
        {doses.items.length === 0 ? <p className="text-ink-soft">{t('Nothing here yet. Doses appear once their time has passed.')}</p> : <DoseTable rows={doses.items} zone={patient.timezone} />}
        {doses.next && <button className="btn-secondary mt-4" onClick={() => void more()}>{t('Show more')}</button>}
      </section>
    </PageShell>
  )
}
