import { useEffect, useState } from 'react'
import { api, backendMode } from '../api'
import PageShell from '../components/PageShell'
import { ErrorNote, cardClass } from '../components/ui'
import { useAdherence } from '../hooks/useAdherence'
import type { Patient } from '../types'

const RANGES = [7, 14, 30]

// 80% رقم شائع كهدف التزام بالأدوية. مؤشر عام وما يغني عن تقييم الطبيب.
const TARGET = 80

const percent = (rate: number | null): string => (rate === null ? '—' : `${rate}%`)
const orDash = (v: string | number | null | undefined): string =>
  v === null || v === undefined || v === '' ? '—' : String(v)

export default function DoctorOverview() {
  const [days, setDays] = useState(7)
  const { data, error } = useAdherence(days)
  const [patient, setPatient] = useState<Patient | null>(null)

  useEffect(() => {
    api
      .getPatient()
      .then(setPatient)
      .catch(() => setPatient(null))
  }, [])

  const s = data?.summary
  const below = s && s.rate !== null && s.rate < TARGET

  return (
    <PageShell
      title="Patient overview"
      intro="Check whether the patient is taking their medicines. A dose counts as missed if it is not confirmed within 30 minutes."
    >
      <ErrorNote message={error} />

      {patient && (
        <section className={`${cardClass} mb-6`}>
          <h2 className="mb-3 text-sm text-navy-400">Patient</h2>
          <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-navy-400">Age</dt>
              <dd>{orDash(patient.age)}</dd>
            </div>
            <div>
              <dt className="text-navy-400">Sex</dt>
              <dd>{patient.sex === 'F' ? 'Female' : patient.sex === 'M' ? 'Male' : '—'}</dd>
            </div>
            <div>
              <dt className="text-navy-400">Weight</dt>
              <dd>{patient.weight_kg ? `${patient.weight_kg} kg` : '—'}</dd>
            </div>
            <div className="sm:col-span-3">
              <dt className="text-navy-400">Conditions</dt>
              <dd dir="auto">{orDash(patient.conditions)}</dd>
            </div>
            <div className="sm:col-span-3">
              <dt className="text-navy-400">Allergies</dt>
              <dd dir="auto">{orDash(patient.allergies)}</dd>
            </div>
            <div className="sm:col-span-3">
              <dt className="text-navy-400">Other medicines</dt>
              <dd dir="auto">{orDash(patient.other_meds)}</dd>
            </div>
          </dl>
        </section>
      )}

      <div className="mb-4 flex flex-wrap items-center gap-2" role="group" aria-label="Time range">
        {RANGES.map((r) => (
          <button
            key={r}
            onClick={() => setDays(r)}
            aria-pressed={days === r}
            className={`rounded-full px-4 py-2 text-sm transition-colors ${
              days === r
                ? 'bg-navy-600 text-white'
                : 'border border-navy-600 text-navy-100/80 hover:text-white'
            }`}
          >
            Last {r} days
          </button>
        ))}
      </div>

      {s && (
        <>
          {s.missed > 0 && (
            <p
              role="status"
              className="mb-4 rounded-xl bg-red-500/15 px-4 py-3 text-sm text-red-100"
            >
              {s.missed} missed {s.missed === 1 ? 'dose' : 'doses'} in this period. Worth a
              follow-up with the patient.
            </p>
          )}

          <div className="grid gap-4 sm:grid-cols-3">
            <div className={cardClass}>
              <p className="text-sm text-navy-400">Adherence</p>
              <p className="mt-1 text-4xl font-medium tracking-tight">{percent(s.rate)}</p>
              <p className="mt-1 text-xs text-navy-400">
                {s.rate === null
                  ? 'No completed doses in this period yet'
                  : below
                    ? `Below the commonly used ${TARGET}% target`
                    : `At or above the commonly used ${TARGET}% target`}
              </p>
            </div>
            <div className={cardClass}>
              <p className="text-sm text-navy-400">Taken</p>
              <p className="mt-1 text-4xl font-medium tracking-tight text-emerald-200">{s.taken}</p>
              <p className="mt-1 text-xs text-navy-400">{s.pending} waiting for a response</p>
            </div>
            <div className={cardClass}>
              <p className="text-sm text-navy-400">Missed</p>
              <p
                className={`mt-1 text-4xl font-medium tracking-tight ${s.missed > 0 ? 'text-red-200' : ''}`}
              >
                {s.missed}
              </p>
            </div>
          </div>

          <section className="mt-8">
            <h2 className="mb-3 text-lg font-medium">By medicine</h2>
            {data && data.by_medicine.length === 0 ? (
              <p className="text-sm text-navy-400">
                Nothing recorded yet. Doses appear here once a reminder time passes.
              </p>
            ) : (
              <ul className="space-y-3">
                {data?.by_medicine.map((m) => (
                  <li key={m.name} className={cardClass}>
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <span className="font-medium">{m.name}</span>
                      <span className="text-sm text-navy-400">
                        {m.taken} taken · {m.missed} missed{m.pending ? ` · ${m.pending} waiting` : ''}
                      </span>
                    </div>
                    <div className="mt-3 flex items-center gap-3">
                      <div
                        className="h-2 flex-1 overflow-hidden rounded-full bg-navy-700"
                        role="progressbar"
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={m.rate ?? 0}
                        aria-label={`${m.name} adherence`}
                      >
                        <div
                          className="h-full rounded-full bg-emerald-300/80"
                          style={{ width: `${m.rate ?? 0}%` }}
                        />
                      </div>
                      <span className="w-12 text-end text-sm text-navy-100">{percent(m.rate)}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}

      <p className="mt-8 text-xs text-navy-400">
        {backendMode
          ? 'Shows the data recorded by the Healix server.'
          : 'Shows data from this device only. With the backend connected, doctors and nurses will see only the patients who agreed to share their data.'}
      </p>
    </PageShell>
  )
}
