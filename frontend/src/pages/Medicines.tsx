import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api, backendMode } from '../api'
import PageShell from '../components/PageShell'
import SeverityChip from '../components/SeverityChip'
import {
  ErrorNote,
  Field,
  cardClass,
  errorText,
  secondaryBtn,
  inputClass,
  primaryBtn,
} from '../components/ui'
import type { Medicine } from '../types'

const emptyForm = { name: '', dose: '', times: '', quantity: '30' }

const byName = (a: Medicine, b: Medicine) => a.name.localeCompare(b.name)

export default function Medicines() {
  const [meds, setMeds] = useState<Medicine[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [form, setForm] = useState(emptyForm)
  const [adding, setAdding] = useState(false)
  const [suggestions, setSuggestions] = useState<string[]>([])
  const [busyId, setBusyId] = useState<number | null>(null)
  const [drugCount, setDrugCount] = useState<number | null>(null)
  const [syncing, setSyncing] = useState(false)

  useEffect(() => {
    api
      .medicines()
      .then((list) => setMeds(list.slice().sort(byName)))
      .catch((e: unknown) => setError(errorText(e)))
      .finally(() => setLoading(false))
    if (backendMode) {
      api
        .drugsCount()
        .then((r) => setDrugCount(r.count))
        .catch(() => setDrugCount(null))
    }
  }, [])

  // اقتراحات أسماء الأدوية أثناء الكتابة (تشتغل مع الـ backend فقط)
  useEffect(() => {
    const q = form.name.trim()
    if (!backendMode || q.length < 2) {
      setSuggestions([])
      return
    }
    const timer = setTimeout(() => {
      api
        .searchDrugs(q)
        .then((r) => setSuggestions(r.map((d) => d.name)))
        .catch(() => setSuggestions([]))
    }, 250)
    return () => clearTimeout(timer)
  }, [form.name])

  const setField = (key: keyof typeof emptyForm) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }))

  async function onAdd(e: FormEvent) {
    e.preventDefault()
    setError('')
    const quantity = Number(form.quantity)
    if (!Number.isInteger(quantity) || quantity < 0) {
      setError('Quantity must be a whole number, like 30.')
      return
    }
    const times = form.times
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean)

    setAdding(true)
    try {
      const med = await api.addMedicine({ name: form.name, dose: form.dose, times, quantity })
      setMeds((list) => [...list, med].sort(byName))
      setForm(emptyForm)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setAdding(false)
    }
  }

  async function run(id: number, action: () => Promise<void>) {
    setBusyId(id)
    setError('')
    try {
      await action()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusyId(null)
    }
  }

  const replace = (med: Medicine) =>
    setMeds((list) => list.map((m) => (m.id === med.id ? med : m)))

  const onTake = (m: Medicine) =>
    run(m.id, async () => {
      const r = await api.takeMedicine(m.id)
      replace({ ...m, quantity: r.remaining })
    })

  const onRecheck = (m: Medicine) => run(m.id, async () => replace(await api.recheckMedicine(m.id)))

  const onRefill = (m: Medicine) => {
    const answer = window.prompt(`New quantity for ${m.name}`, String(m.quantity))
    if (answer === null) return
    const quantity = Number(answer)
    if (!Number.isInteger(quantity) || quantity < 0) {
      setError('Quantity must be a whole number, like 30.')
      return
    }
    void run(m.id, async () => replace(await api.setQuantity(m.id, quantity)))
  }

  const onDelete = (m: Medicine) => {
    if (!window.confirm(`Delete ${m.name} and its dose history?`)) return
    void run(m.id, async () => {
      await api.deleteMedicine(m.id)
      setMeds((list) => list.filter((x) => x.id !== m.id))
    })
  }

  async function onSync() {
    setSyncing(true)
    setError('')
    try {
      setDrugCount((await api.syncCatalog()).count)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setSyncing(false)
    }
  }

  return (
    <PageShell
      title="Your medicines"
      intro="Add each medicine with the times you take it. You will get a reminder at each time, with what the medicine is for."
    >
      {backendMode && drugCount === 0 && (
        <div className={`${cardClass} mb-6 flex flex-wrap items-center justify-between gap-3`}>
          <p className="text-sm text-navy-100/80">
            The drug list is empty, so names won&apos;t autocomplete yet.
          </p>
          <button className={secondaryBtn} onClick={onSync} disabled={syncing}>
            {syncing ? 'Downloading…' : 'Download drug list'}
          </button>
        </div>
      )}

      <form onSubmit={onAdd} className={`${cardClass} mb-6 space-y-4`}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Medicine" hint="Generic name works best, like Paracetamol.">
            <input
              className={inputClass}
              list="drug-names"
              placeholder="e.g. Paracetamol"
              value={form.name}
              onChange={setField('name')}
              required
            />
            <datalist id="drug-names">
              {suggestions.map((n) => (
                <option key={n} value={n} />
              ))}
            </datalist>
          </Field>
          <Field label="Dose">
            <input
              className={inputClass}
              placeholder="e.g. 500mg, 1 tablet"
              value={form.dose}
              onChange={setField('dose')}
              required
            />
          </Field>
          <Field label="Times each day" hint="24-hour, separated by commas.">
            <input
              className={inputClass}
              placeholder="e.g. 08:00, 20:00"
              value={form.times}
              onChange={setField('times')}
              required
            />
          </Field>
          <Field label="Quantity in the pack" hint="Doses left. You'll be warned when it runs low.">
            <input
              className={inputClass}
              inputMode="numeric"
              value={form.quantity}
              onChange={setField('quantity')}
              required
            />
          </Field>
        </div>

        <ErrorNote message={error} />

        <button type="submit" className={primaryBtn} disabled={adding}>
          {adding ? (backendMode ? 'Checking with AI…' : 'Adding…') : 'Add medicine'}
        </button>
      </form>

      {loading ? (
        <p className="text-sm text-navy-400">Loading…</p>
      ) : meds.length === 0 ? (
        <p className="text-sm text-navy-400">No medicines yet. Add the first one above.</p>
      ) : (
        <ul className="space-y-4">
          {meds.map((m) => {
            const low = m.quantity <= m.low_threshold
            const busy = busyId === m.id
            return (
              <li key={m.id} className={cardClass}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-medium leading-tight">{m.name}</h2>
                    <p className="text-sm text-navy-400">{m.dose}</p>
                  </div>
                  {m.review && <SeverityChip severity={m.review.severity} />}
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
                  {m.times.map((t) => (
                    <span key={t} className="rounded-md bg-navy-700 px-2 py-1 text-navy-100">
                      {t}
                    </span>
                  ))}
                  <span className={low ? 'text-amber-200' : 'text-navy-400'}>
                    {m.quantity} left{low ? ' · running low' : ''}
                  </span>
                </div>

                <div className="mt-4 text-sm leading-relaxed text-navy-100 space-y-2">
                  {m.review ? (
                    <>
                      {m.review.usage_text && (
                        <p dir="auto">
                          <span className="text-navy-400">What it&apos;s for: </span>
                          {m.review.usage_text}
                        </p>
                      )}
                      {m.review.benefits && (
                        <p dir="auto">
                          <span className="text-navy-400">Benefit: </span>
                          {m.review.benefits}
                        </p>
                      )}
                      {m.review.warnings.length > 0 && (
                        <ul dir="auto" className="list-disc ps-5 space-y-1 text-navy-100/80">
                          {m.review.warnings.map((w, i) => (
                            <li key={i}>{w}</li>
                          ))}
                        </ul>
                      )}
                      {m.review.advice && <p dir="auto">{m.review.advice}</p>}
                    </>
                  ) : (
                    <p className="text-navy-400">
                      {backendMode
                        ? 'No AI review yet. Press Re-check.'
                        : 'The AI review and what this medicine is for will appear here once the backend is connected.'}
                    </p>
                  )}
                </div>

                <div className="mt-5 flex flex-wrap gap-2">
                  <button className={secondaryBtn} disabled={busy} onClick={() => onTake(m)}>
                    Mark dose taken
                  </button>
                  {backendMode && (
                    <button className={secondaryBtn} disabled={busy} onClick={() => onRecheck(m)}>
                      Re-check
                    </button>
                  )}
                  <button className={secondaryBtn} disabled={busy} onClick={() => onRefill(m)}>
                    Update quantity
                  </button>
                  <button className={secondaryBtn} disabled={busy} onClick={() => onDelete(m)}>
                    Delete
                  </button>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </PageShell>
  )
}
