import { useState } from 'react'
import PageShell from '../components/PageShell'
import { ErrorNote, tableWrapClass } from '../components/ui'
import { useAdherence } from '../hooks/useAdherence'
import type { DoseStatus } from '../types'

const RANGES = [7, 14, 30]

const statusStyle: Record<DoseStatus, string> = {
  taken: 'bg-emerald-400/20 text-emerald-200',
  missed: 'bg-red-500/25 text-red-200',
  pending: 'bg-amber-400/20 text-amber-200',
}

const formatWhen = (iso: string): string =>
  new Date(iso).toLocaleString([], {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })

export default function DoctorDoses() {
  const [days, setDays] = useState(7)
  const { data, error } = useAdherence(days)

  return (
    <PageShell
      title="Dose log"
      intro="Every scheduled dose and whether the patient confirmed it, newest first."
    >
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

      <ErrorNote message={error} />

      {data && data.events.length === 0 && (
        <p className="text-sm text-navy-400">
          No doses recorded in this period yet. They appear once a reminder time passes.
        </p>
      )}

      {data && data.events.length > 0 && (
        <div className={tableWrapClass}>
          <table className="w-full text-left text-sm">
            <thead className="text-navy-400">
              <tr>
                <th className="px-5 py-3 font-normal">Due</th>
                <th className="px-5 py-3 font-normal">Medicine</th>
                <th className="px-5 py-3 font-normal">Status</th>
                <th className="px-5 py-3 font-normal">Confirmed at</th>
              </tr>
            </thead>
            <tbody>
              {data.events.map((e) => (
                <tr key={e.id} className="border-t border-navy-700">
                  <td className="whitespace-nowrap px-5 py-3 text-navy-100/80">{formatWhen(e.due_at)}</td>
                  <td className="px-5 py-3">
                    {e.name} <span className="text-navy-400">{e.dose}</span>
                  </td>
                  <td className="px-5 py-3">
                    <span
                      className={`inline-block rounded-full px-2.5 py-1 text-xs font-medium capitalize ${statusStyle[e.status]}`}
                    >
                      {e.status}
                    </span>
                  </td>
                  <td className="whitespace-nowrap px-5 py-3 text-navy-400">
                    {e.responded_at ? formatWhen(e.responded_at) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </PageShell>
  )
}
