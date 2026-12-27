import { Plus, Trash2 } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import { useLanguage } from '../i18n'
import type { Frequency, Medicine, MedicineInput, Schedule } from '../types'
import { ErrorNote, Field, errorText } from './ui'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const newSlot = (time = '08:00'): Schedule => ({ time, frequency: 'daily', days_of_week: null, interval_days: null })

export default function MedicineForm({ medicine, onSave, onCancel }: {
  medicine?: Medicine; onSave: (m: MedicineInput) => Promise<void>; onCancel: () => void
}) {
  const { t } = useLanguage()
  const listId = useId()
  const [form, setForm] = useState({
    name: medicine?.name ?? '', dose: medicine?.dose ?? '', instructions: medicine?.instructions ?? '',
    quantity: String(medicine?.quantity ?? 30), low: String(medicine?.low_threshold ?? 5),
    start: medicine?.start_date ?? '', end: medicine?.end_date ?? '',
  })
  const [slots, setSlots] = useState<Schedule[]>(medicine?.schedules ?? [newSlot()])
  const [suggestions, setSuggestions] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const q = form.name.trim()
    if (q.length < 2 || q === medicine?.name) return setSuggestions([])
    const timer = setTimeout(() => {
      api.searchDrugs(q).then((r) => setSuggestions(r.map((d) => d.name))).catch(() => setSuggestions([]))
    }, 250)
    return () => clearTimeout(timer)
  }, [form.name, medicine?.name])

  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const change = (i: number, patch: Partial<Schedule>) => setSlots((all) => all.map((s, n) => (n === i ? { ...s, ...patch } : s)))
  const setFrequency = (i: number, frequency: Frequency) =>
    change(i, { frequency, days_of_week: frequency === 'weekly' ? [0] : null, interval_days: frequency === 'interval' ? 2 : null })
  const toggleDay = (i: number, day: number) => {
    const days = slots[i].days_of_week ?? []
    change(i, { days_of_week: days.includes(day) ? days.filter((d) => d !== day) : [...days, day].sort() })
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await onSave({
        name: form.name, dose: form.dose, instructions: form.instructions, quantity: Number(form.quantity),
        low_threshold: Number(form.low), start_date: form.start || null, end_date: form.end || null, schedules: slots,
      })
    } catch (err) {
      setError(errorText(err))
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="panel mb-6 space-y-5 border-sage-light" aria-label={t(medicine ? 'Edit medicine' : 'Add a medicine')}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t('Medicine')} hint={t('Generic name works best, like Paracetamol.')}>
          <input className="input" list={listId} autoFocus maxLength={200} value={form.name} onChange={set('name')} required />
          <datalist id={listId}>{suggestions.map((n) => <option key={n} value={n} />)}</datalist>
        </Field>
        <Field label={t('Dose')} hint={t('Exactly as prescribed, like 500mg or 1 tablet.')}>
          <input className="input" maxLength={120} value={form.dose} onChange={set('dose')} required />
        </Field>
      </div>

      <fieldset>
        <legend className="mb-2 text-sm font-semibold">{t('When do you take it?')}</legend>
        <ul className="space-y-2">
          {slots.map((s, i) => (
            <li key={i} className="flex flex-wrap items-center gap-2 rounded-lg bg-paper p-2">
              <input type="time" className="input !w-36" aria-label={t('Time')} required value={s.time} onChange={(e) => change(i, { time: e.target.value })} />
              <select className="input !w-auto" aria-label={t('How often')} value={s.frequency} onChange={(e) => setFrequency(i, e.target.value as Frequency)}>
                <option value="daily">{t('Every day')}</option>
                <option value="weekly">{t('On certain days')}</option>
                <option value="interval">{t('Every few days')}</option>
              </select>
              {s.frequency === 'weekly' && (
                <div className="flex flex-wrap gap-1">
                  {DAYS.map((d, n) => (
                    <button key={d} type="button" aria-pressed={s.days_of_week?.includes(n)} onClick={() => toggleDay(i, n)}
                      className="min-h-11 rounded-lg border border-[#C5CFC7] bg-white px-2.5 text-sm font-semibold aria-pressed:border-sage-deep aria-pressed:bg-sage-deep aria-pressed:text-white">
                      {t(d)}
                    </button>
                  ))}
                </div>
              )}
              {s.frequency === 'interval' && (
                <label className="flex items-center gap-2 text-sm">
                  {t('Days between doses')}
                  <input type="number" className="input !w-20" min={2} max={90} required value={s.interval_days ?? 2}
                    onChange={(e) => change(i, { interval_days: Number(e.target.value) })} />
                </label>
              )}
              {slots.length > 1 && (
                <button type="button" className="btn-quiet ms-auto" aria-label={t('Remove this time')} onClick={() => setSlots(slots.filter((_, n) => n !== i))}>
                  <Trash2 size={17} />
                </button>
              )}
            </li>
          ))}
        </ul>
        {slots.length < 24 && (
          <button type="button" className="btn-quiet mt-1" onClick={() => setSlots([...slots, newSlot('20:00')])}>
            <Plus size={17} aria-hidden="true" /> {t('Add another time')}
          </button>
        )}
      </fieldset>

      <Field label={t('Instructions')} hint={t('Optional. For example: after food, with a full glass of water.')}>
        <textarea className="input min-h-20" dir="auto" maxLength={1000} value={form.instructions} onChange={set('instructions')} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-4">
        <Field label={t('Start date')}><input type="date" className="input" value={form.start} onChange={set('start')} /></Field>
        <Field label={t('End date')}><input type="date" className="input" min={form.start || undefined} value={form.end} onChange={set('end')} /></Field>
        <Field label={t('Doses in the pack')}><input type="number" className="input" min={0} max={100000} required value={form.quantity} onChange={set('quantity')} /></Field>
        <Field label={t('Warn me at')}><input type="number" className="input" min={0} max={10000} required value={form.low} onChange={set('low')} /></Field>
      </div>

      <ErrorNote message={error} />
      <div className="flex gap-2">
        <button className="btn-primary" disabled={busy}>{t(busy ? 'Saving…' : medicine ? 'Save changes' : 'Add medicine')}</button>
        <button type="button" className="btn-quiet" onClick={onCancel}>{t('Cancel')}</button>
      </div>
    </form>
  )
}
