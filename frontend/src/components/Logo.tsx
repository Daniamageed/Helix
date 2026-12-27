import { Link } from 'react-router-dom'
import { useLanguage } from '../i18n'

export default function Logo({ to = '/' }: { to?: string }) {
  const { t } = useLanguage()
  return (
    <Link to={to} aria-label={t('Healix home')} className="inline-flex items-center gap-2.5 rounded-lg text-xl font-bold tracking-tight text-ink">
      <img src="/icon.svg" alt="" width="34" height="34" />
      <span dir="ltr">Healix</span>
    </Link>
  )
}
