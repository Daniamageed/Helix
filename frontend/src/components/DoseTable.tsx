import type { ReactNode } from 'react'
import { useLanguage } from '../i18n'
import { useWhen } from '../lib/time'
import type { Dose } from '../types'
import { DoseTag } from './ui'

export default function DoseTable({ rows, zone, action }: { rows: Dose[]; zone?: string; action?: (d: Dose) => ReactNode }) {
  const { t } = useLanguage()
  const when = useWhen(zone)
  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-white">
      <table className="w-full text-start text-sm">
        <thead className="bg-paper text-ink-soft">
          <tr>{['Due', 'Medicine', 'Status', 'Confirmed at', ...(action ? [''] : [])].map((h) => (
            <th key={h} className="px-4 py-3 text-start font-semibold sm:px-5">{h && t(h)}</th>
          ))}</tr>
        </thead>
        <tbody>
          {rows.map((d) => (
            <tr key={d.id} className="border-t border-line">
              <td className="whitespace-nowrap px-4 py-3 tabular-nums sm:px-5">{when(d.due_at)}</td>
              <td className="px-4 py-3 sm:px-5" dir="auto"><span className="font-semibold">{d.name}</span> <span className="text-ink-soft">{d.dose}</span></td>
              <td className="px-4 py-3 sm:px-5"><DoseTag status={d.status} /></td>
              <td className="whitespace-nowrap px-4 py-3 text-ink-soft sm:px-5">{d.status === 'taken' && d.responded_at ? when(d.responded_at) : '—'}</td>
              {action && <td className="px-2 py-1 text-end">{action(d)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
