import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import { useLanguage } from '../i18n'
import { pushState, turnOnPush } from '../notifications'
import type { PushState } from '../notifications'
import type { NotificationSettings } from '../types'
import { PUSH_HINTS } from './NotificationToggle'
import TestMessage from './TestMessage'
import { ErrorNote, errorText } from './ui'

/** On the first page until a message can reach this person: without one, Healix reminds only while it is open. */
export default function ReminderPrompt() {
  const { t } = useLanguage()
  const { user } = useAuth()
  const [push, setPush] = useState<PushState | null>(null)
  const [settings, setSettings] = useState<NotificationSettings | null>(null)
  const [chosen, setChosen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    pushState().then(setPush).catch(() => setPush('unsupported'))
    api.notificationSettings().then(setSettings).catch(() => undefined)
  }, [])

  if (!user || !push || !settings) return null
  const on = push === 'on' || settings.push_browsers > 0 || settings.email_enabled || settings.whatsapp_enabled
  if (on && !chosen) return null

  async function choose(action: () => Promise<unknown>) {
    setBusy(true)
    setError('')
    try {
      await action()
      setChosen(true)
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="panel mb-4">
      <h2 className="text-lg font-bold">{t(on ? 'Reminders are on' : 'Get a message when a dose is due')}</h2>
      {on ? (
        <div className="mt-4 flex flex-wrap items-start gap-3">
          <TestMessage />
          <Link to="/patient/notifications" className="btn-quiet">{t('More choices')}</Link>
        </div>
      ) : (
        <>
          <p className="mt-1 text-ink-soft">{t('Until you choose a way, Healix reminds you only while this page is open.')}</p>
          <div className="mt-5 flex flex-wrap gap-3">
            {push === 'off' && (
              <button className="btn-primary" disabled={busy} onClick={() => void choose(async () => setPush(await turnOnPush(user.id)))}>
                {t('Notify me on this device')}
              </button>
            )}
            <button className={push === 'off' ? 'btn-secondary' : 'btn-primary'} disabled={busy}
              onClick={() => void choose(async () => setSettings(await api.updateNotifications({ email_enabled: true })))}>
              {t('Remind me by email')}
            </button>
          </div>
          {push !== 'off' && <p className="mt-4 text-sm text-ink-soft">{t(PUSH_HINTS[push])}</p>}
          <ErrorNote message={error} />
        </>
      )}
    </section>
  )
}
