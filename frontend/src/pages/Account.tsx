import { useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { ErrorNote, Field, PageShell, SavedNote, errorText, PasswordInput } from '../components/ui'
import { useLanguage } from '../i18n'
import { syncPush, turnOffPush } from '../notifications'

function useForm(action: () => Promise<void>) {
  const [state, setState] = useState({ busy: false, saved: false, error: '' })
  return {
    ...state,
    submit: (e: FormEvent) => {
      e.preventDefault()
      setState({ busy: true, saved: false, error: '' })
      action()
        .then(() => setState({ busy: false, saved: true, error: '' }))
        .catch((err: unknown) => setState({ busy: false, saved: false, error: errorText(err) }))
    },
  }
}

export default function Account() {
  const { t } = useLanguage()
  const { user, setUser } = useAuth()
  const zones = useMemo(() => Intl.supportedValuesOf('timeZone'), [])
  const [name, setName] = useState(user?.full_name ?? '')
  const [zone, setZone] = useState(user?.timezone ?? 'Asia/Baghdad')
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')

  const details = useForm(async () => setUser(await api.updateAccount({ full_name: name, timezone: zone })))
  const password = useForm(async () => {
    const changed = await api.changePassword(current, next)
    setUser(changed)
    await syncPush(changed.id).catch(() => undefined) // the change disconnected every browser, this one too
    setCurrent('')
    setNext('')
  })
  const removal = useForm(async () => {
    if (!window.confirm(t('Permanently delete your account and all your health data? This cannot be undone.'))) return
    await api.deleteAccount(confirmPassword)
    await turnOffPush().catch(() => undefined)
    setUser(null)
  })

  return (
    <PageShell title={t('Account')} intro={user?.email}>
      <div className="space-y-6">
        <form onSubmit={details.submit} className="panel space-y-4">
          <h2 className="text-lg font-bold">{t('Your details')}</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('Name')}><input className="input" autoComplete="name" maxLength={120} value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label={t('Timezone')} hint={t('Reminders follow this clock.')}>
              <select className="input" dir="ltr" value={zone} onChange={(e) => setZone(e.target.value)}>
                {(zones.includes(zone) ? zones : [zone, ...zones]).map((z) => <option key={z}>{z}</option>)}
              </select>
            </Field>
          </div>
          <ErrorNote message={details.error} />
          <div className="flex items-center gap-4"><button className="btn-primary" disabled={details.busy}>{t('Save changes')}</button><SavedNote show={details.saved} /></div>
        </form>

        <form onSubmit={password.submit} className="panel space-y-4">
          <h2 className="text-lg font-bold">{t('Change password')}</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('Current password')}><PasswordInput value={current} onChange={setCurrent} /></Field>
            <Field label={t('New password')} hint={t('At least 10 characters. A short sentence works well.')}><PasswordInput value={next} onChange={setNext} isNew /></Field>
          </div>
          <ErrorNote message={password.error} />
          <div className="flex items-center gap-4"><button className="btn-primary" disabled={password.busy}>{t('Change password')}</button><SavedNote show={password.saved} text="Changed. Other devices were signed out." /></div>
        </form>

        <form onSubmit={removal.submit} className="panel space-y-4">
          <h2 className="text-lg font-bold">{t('Delete account')}</h2>
          <p className="text-ink-soft">{t('Removes your medicines, history, conversations and reminders for good.')}</p>
          <div className="max-w-sm"><Field label={t('Current password')}><PasswordInput value={confirmPassword} onChange={setConfirmPassword} /></Field></div>
          <ErrorNote message={removal.error} />
          <button className="btn-danger" disabled={removal.busy}>{t('Delete my account')}</button>
        </form>
      </div>
    </PageShell>
  )
}
