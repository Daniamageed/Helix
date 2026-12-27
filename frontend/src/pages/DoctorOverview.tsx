import { ChevronRight } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import { ErrorNote, Loading, PageShell, errorText } from '../components/ui'
import { useLanguage } from '../i18n'

export default function DoctorOverview() {
  const { t } = useLanguage()
  const { user } = useAuth()
  const [patients, setPatients] = useState<{ id: number; name: string }[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { api.clinicPatients().then(setPatients).catch((e: unknown) => setError(errorText(e))) }, [])
  return (
    <PageShell title={t('Patients')} intro={t('People who chose to share their dose record with you.')}>
      <ErrorNote message={error} />
      {!patients ? !error && <Loading /> : patients.length === 0 ? (
        <div className="panel">
          <p className="font-semibold">{t('No one has shared with you yet.')}</p>
          <p className="mt-1 text-ink-soft">{t('Ask your patient to open Health profile and give access to {email}.', { email: user?.email ?? '' })}</p>
        </div>
      ) : (
        <ul className="divide-y divide-line rounded-xl border border-line bg-white">
          {patients.map((p) => (
            <li key={p.id}>
              <Link to={`/doctor/patients/${p.id}`} className="flex min-h-14 items-center justify-between px-5 font-semibold hover:bg-paper">
                <span dir="auto">{p.name}</span><ChevronRight size={18} className="text-ink-soft rtl:rotate-180" aria-hidden="true" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </PageShell>
  )
}
