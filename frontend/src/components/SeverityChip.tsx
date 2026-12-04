import type { Severity } from '../types'

const styles: Record<Severity, string> = {
  info: 'bg-navy-700 text-navy-100',
  caution: 'bg-amber-400/20 text-amber-200',
  serious: 'bg-red-500/25 text-red-200',
  unknown: 'bg-navy-700 text-navy-400',
}

const labels: Record<Severity, string> = {
  info: 'No concerns noted',
  caution: 'Needs attention',
  serious: 'Check with your doctor',
  unknown: 'Not checked yet',
}

export default function SeverityChip({ severity }: { severity: Severity }) {
  return (
    <span className={`inline-block rounded-full px-2.5 py-1 text-xs font-medium ${styles[severity]}`}>
      {labels[severity]}
    </span>
  )
}
