import { useLanguage } from '../i18n'
import type { Severity } from '../types'

const styles: Record<Severity, string> = {
  info: 'bg-mist text-sage-deep', caution: 'bg-amber-soft text-amber', serious: 'bg-clay-soft text-clay', unknown: 'bg-line text-ink-soft',
}
const labels: Record<Severity, string> = {
  info: 'No concerns noted', caution: 'Needs attention', serious: 'Check with your doctor', unknown: 'Not checked yet',
}

export default function SeverityChip({ severity }: { severity: Severity }) {
  const { t } = useLanguage()
  return <span className={`tag ${styles[severity]}`}>{t(labels[severity])}</span>
}
