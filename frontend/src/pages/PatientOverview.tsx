import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import PageShell from '../components/PageShell'
import { ErrorNote, cardClass, errorText, secondaryBtn, primaryBtn } from '../components/ui'
import { useAdherence } from '../hooks/useAdherence'
import { buildSlots, formatIn, minutesUntil } from '../lib/schedule'
import type { SlotStatus } from '../lib/schedule'
import type { Medicine } from '../types'

const slotStyle: Record<SlotStatus, string> = {
  taken: 'bg-emerald-400/20 text-emerald-200',
  missed: 'bg-red-500/25 text-red-200',
  pending: 'bg-amber-400/20 text-amber-200',
  upcoming: 'bg-navy-700 text-navy-100/80',
  unrecorded: 'bg-navy-700 text-navy-400',
}

const slotLabel: Record<SlotStatus, string> = {
  taken: 'Taken',
  missed: 'Missed',
  pending: 'Waiting',
  upcoming: 'Upcoming',
  unrecorded: 'Not recorded',
}

export default function PatientOverview() {
  const { data, error, reload } = useAdherence(7)
  const [meds, setMeds] = useState<Medicine[] | null>(null)
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [now, setNow] = useState(() => new Date())

  const loadMeds = () =>
    api
      .medicines()
      .then(setMeds)
      .catch((e: unknown) => setActionError(errorText(e)))

  useEffect(() => {
    void loadMeds()
    const timer = setInterval(() => {
      void loadMeds()
      setNow(new Date())
    }, 15000)
    return () => clearInterval(timer)
  }, [])

  async function markTaken(medicineId: number, key: string) {
    setBusy(key)
    setActionError('')
    try {
      await api.takeMedicine(medicineId)
      await Promise.all([loadMeds(), reload()])
    } catch (e) {
      setActionError(errorText(e))
    } finally {
      setBusy(null)
    }
  }

  if (meds === null) {
    return (
      <PageShell title="Today">
        <ErrorNote message={error || actionError} />
        <p className="text-sm text-navy-400">Loading…</p>
      </PageShell>
    )
  }

  const slots = buildSlots(meds, data?.events ?? [], now)
  const next = slots.find((s) => s.status === 'upcoming')
  const takenToday = slots.filter((s) => s.status === 'taken').length
  const lowStock = meds.filter((m) => m.quantity <= m.low_threshold)
  const rate = data?.summary.rate ?? null
  const today = now.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' })

  if (meds.length === 0) {
    return (
      <PageShell title="Today" intro={today}>
        <div className={cardClass}>
          <p className="mb-4 text-navy-100">
            You haven&apos;t added any medicines yet. Start with your health profile, then add the
            medicines you take.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link to="/patient/medicines" className={`${primaryBtn} inline-block`}>
              Add a medicine
            </Link>
            <Link to="/patient/profile" className={`${secondaryBtn} inline-block`}>
              Health profile
            </Link>
          </div>
        </div>
      </PageShell>
    )
  }

  return (
    <PageShell title="Today" intro={today}>
      <ErrorNote message={error || actionError} />

      <div className="grid gap-4 sm:grid-cols-3">
        <div className={`${cardClass} sm:col-span-1`}>
          <p className="text-sm text-navy-400">Next dose</p>
          {next ? (
            <>
              <p className="mt-1 text-2xl font-medium tracking-tight">{next.name}</p>
              <p className="text-sm text-navy-400">{next.dose}</p>
              <p className="mt-2 text-sm text-navy-100">
                {next.time} · {formatIn(minutesUntil(next.time, now))}
              </p>
            </>
          ) : (
            <p className="mt-2 text-navy-100">No more doses today.</p>
          )}
        </div>
        <div className={cardClass}>
          <p className="text-sm text-navy-400">Taken today</p>
          <p className="mt-1 text-4xl font-medium tracking-tight">
            {takenToday}
            <span className="text-xl text-navy-400"> / {slots.length}</span>
          </p>
        </div>
        <div className={cardClass}>
          <p className="text-sm text-navy-400">Last 7 days</p>
          <p className="mt-1 text-4xl font-medium tracking-tight">{rate === null ? '—' : `${rate}%`}</p>
          <p className="mt-1 text-xs text-navy-400">
            {rate === null ? 'Not enough doses yet' : 'of doses taken on time'}
          </p>
        </div>
      </div>

      <section className="mt-8">
        <h2 className="mb-3 text-lg font-medium">Today&apos;s schedule</h2>
        <ul className="space-y-3">
          {slots.map((s) => (
            <li key={s.key} className={`${cardClass} !p-4 flex flex-wrap items-center gap-3`}>
              <span className="w-14 text-lg font-medium tabular-nums">{s.time}</span>
              <div className="min-w-0 flex-1">
                <p className="font-medium leading-tight">{s.name}</p>
                <p className="text-sm text-navy-400">{s.dose}</p>
              </div>
              <span
                className={`inline-block rounded-full px-2.5 py-1 text-xs font-medium ${slotStyle[s.status]}`}
              >
                {slotLabel[s.status]}
              </span>
              {(s.status === 'pending' || s.status === 'missed' || s.status === 'unrecorded') && (
                <button
                  className={secondaryBtn}
                  disabled={busy === s.key}
                  onClick={() => markTaken(s.medicine_id, s.key)}
                >
                  Mark taken
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>

      {lowStock.length > 0 && (
        <section className="mt-8">
          <h2 className="mb-3 text-lg font-medium">Running low</h2>
          <ul className="space-y-2">
            {lowStock.map((m) => (
              <li key={m.id} className={`${cardClass} !p-4 flex items-center justify-between gap-3`}>
                <span>{m.name}</span>
                <span className="text-sm text-amber-200">{m.quantity} doses left</span>
              </li>
            ))}
          </ul>
          <Link to="/patient/medicines" className="mt-3 inline-block text-sm text-navy-100/80 underline">
            Update quantities
          </Link>
        </section>
      )}
    </PageShell>
  )
}
