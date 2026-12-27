import { Plus } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import MedicineForm from '../components/MedicineForm'
import SeverityChip from '../components/SeverityChip'
import { ErrorNote, Loading, PageShell, errorText } from '../components/ui'
import { useLanguage } from '../i18n'
import { useClock } from '../lib/time'
import type { Medicine, Schedule } from '../types'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function useScheduleText() {
  const { t } = useLanguage()
  const clock = useClock()
  return (s: Schedule) => {
    if (s.frequency === 'weekly') return `${clock(s.time)} · ${s.days_of_week?.map((d) => t(DAYS[d])).join(' ')}`
    if (s.frequency === 'interval') return `${clock(s.time)} · ${t('every {n} days', { n: s.interval_days ?? 0 })}`
    return clock(s.time)
  }
}

export default function Medicines() {
  const { t } = useLanguage()
  const scheduleText = useScheduleText()
  const [meds, setMeds] = useState<Medicine[] | null>(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState<number | 'new' | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)

  const load = useCallback(() => api.medicines().then(setMeds).catch((e: unknown) => setError(errorText(e))), [])
  useEffect(() => void load(), [load])

  // The AI check runs in the background; look again while one is waiting.
  const waiting = meds?.some((m) => m.review_status === 'queued') ?? false
  useEffect(() => {
    if (!waiting) return
    const timer = setInterval(() => void load(), 5000)
    return () => clearInterval(timer)
  }, [waiting, load])

  async function run(id: number, action: () => Promise<unknown>) {
    setBusyId(id)
    setError('')
    try {
      await action()
      await load()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusyId(null)
    }
  }

  const refill = (m: Medicine) => {
    const answer = window.prompt(t('New quantity for {name}', { name: m.name }), String(m.quantity))
    if (answer === null) return
    const quantity = Number(answer)
    if (!answer.trim() || !Number.isInteger(quantity) || quantity < 0) return setError('Quantity must be a whole number, like 30.')
    void run(m.id, () => api.setQuantity(m.id, quantity))
  }
  const remove = (m: Medicine) => {
    if (window.confirm(t('Delete {name} and its dose history?', { name: m.name }))) void run(m.id, () => api.deleteMedicine(m.id))
  }

  return (
    <PageShell title={t('Your medicines')} intro={t('Add each medicine as your doctor prescribed it.')}
      action={open !== 'new' && (
        <button className="btn-primary" onClick={() => setOpen('new')}><Plus size={18} aria-hidden="true" /> {t('Add a medicine')}</button>
      )}>
      <ErrorNote message={error} />
      {open === 'new' && (
        <MedicineForm onCancel={() => setOpen(null)} onSave={async (m) => { await api.addMedicine(m); setOpen(null); await load() }} />
      )}
      {!meds ? !error && <Loading /> : meds.length === 0 && open !== 'new' ? (
        <p className="panel text-ink-soft">{t('No medicines yet. Add the first one from your prescription.')}</p>
      ) : (
        <ul className="space-y-4">
          {meds.map((m) => open === m.id ? (
            <li key={m.id}>
              <MedicineForm medicine={m} onCancel={() => setOpen(null)}
                onSave={async (body) => { await api.editMedicine(m.id, body); setOpen(null); await load() }} />
            </li>
          ) : (
            <li key={m.id} className="panel">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold" dir="auto">{m.name}</h2>
                  <p className="text-ink-soft" dir="auto">{m.dose}</p>
                </div>
                {m.review && <SeverityChip severity={m.review.severity} />}
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
                {m.schedules.map((s, i) => <span key={i} className="tag bg-mist !text-sm text-sage-deep">{scheduleText(s)}</span>)}
                <span className={m.quantity <= m.low_threshold ? 'font-semibold text-amber' : 'text-ink-soft'}>
                  {t('{count} left', { count: m.quantity })}{m.quantity <= m.low_threshold && ` · ${t('running low')}`}
                </span>
              </div>
              {m.instructions && <p className="mt-3" dir="auto">{m.instructions}</p>}

              {m.review_status === 'queued' && <p className="mt-3 text-sm text-ink-soft" role="status">{t('Checking this medicine. You can keep using the page.')}</p>}
              {m.review && (
                <details className="mt-3 rounded-lg bg-paper px-4 py-3" open={m.review.severity === 'serious' || undefined}>
                  <summary className="cursor-pointer text-sm font-semibold">{t('About this medicine')}</summary>
                  <div className="mt-2 space-y-2 text-sm">
                    {m.review.usage_text && <p dir="auto"><strong>{t("What it's for: ")}</strong>{m.review.usage_text}</p>}
                    {m.review.benefits && <p dir="auto"><strong>{t('Benefit: ')}</strong>{m.review.benefits}</p>}
                    {m.review.advice && <p dir="auto">{m.review.advice}</p>}
                    <ul className="list-disc space-y-1 ps-5">{m.review.warnings.map((w, i) => <li key={i} dir="auto">{w}</li>)}</ul>
                    <button className="btn-quiet -ms-3" disabled={busyId === m.id || m.review_status === 'queued'} onClick={() => void run(m.id, () => api.recheckMedicine(m.id))}>
                      {t('Check again')}
                    </button>
                  </div>
                </details>
              )}

              <div className="mt-4 flex flex-wrap gap-2">
                <button className="btn-secondary" disabled={busyId === m.id} onClick={() => void run(m.id, () => api.takeMedicine(m.id))}>{t('Mark dose taken')}</button>
                <button className="btn-quiet" onClick={() => setOpen(m.id)}>{t('Edit')}</button>
                <button className="btn-quiet" disabled={busyId === m.id} onClick={() => refill(m)}>{t('Update quantity')}</button>
                <button className="btn-quiet !text-clay" disabled={busyId === m.id} onClick={() => remove(m)}>{t('Delete')}</button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </PageShell>
  )
}
