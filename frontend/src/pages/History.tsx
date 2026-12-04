import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import PageShell from '../components/PageShell'
import { ErrorNote, cardClass, errorText, secondaryBtn, tableWrapClass } from '../components/ui'
import type { HistoryRow } from '../types'

const formatWhen = (iso: string): string =>
  new Date(iso).toLocaleString([], {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })

export default function History() {
  const [rows, setRows] = useState<HistoryRow[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .history()
      .then(setRows)
      .catch((e: unknown) => setError(errorText(e)))
  }, [])

  return (
    <PageShell title="Dose history" intro="Every dose you confirm as taken is recorded here, newest first.">
      <ErrorNote message={error} />

      {rows && rows.length === 0 && (
        <div className={cardClass}>
          <p className="text-navy-100/80 text-sm mb-4">
            No doses yet. They appear here when you press Taken on a reminder.
          </p>
          <Link to="/patient/medicines" className={`${secondaryBtn} inline-block`}>
            Go to medicines
          </Link>
        </div>
      )}

      {rows && rows.length > 0 && (
        <div className={tableWrapClass}>
          <table className="w-full text-sm text-left">
            <thead className="text-navy-400">
              <tr>
                <th className="font-normal px-5 py-3">When</th>
                <th className="font-normal px-5 py-3">Medicine</th>
                <th className="font-normal px-5 py-3">Dose</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-t border-navy-700">
                  <td className="px-5 py-3 text-navy-100/80 whitespace-nowrap">{formatWhen(r.taken_at)}</td>
                  <td className="px-5 py-3 text-white">{r.name}</td>
                  <td className="px-5 py-3 text-navy-100/80">{r.dose}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </PageShell>
  )
}
