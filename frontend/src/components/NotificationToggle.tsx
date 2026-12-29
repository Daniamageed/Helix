import { useEffect, useState } from 'react'
import { useAuth } from '../auth'
import { useLanguage } from '../i18n'
import { pushState, turnOffPush, turnOnPush } from '../notifications'
import type { PushState } from '../notifications'
import { ErrorNote, Toggle, errorText } from './ui'

export const PUSH_HINTS: Record<PushState, string> = {
  on: 'Reminders reach this device even when Healix is closed.',
  off: 'Reminders reach this device even when Healix is closed. The name of the medicine shows on the screen.',
  blocked: 'Blocked in your browser settings. Allow notifications for this site there, then reload.',
  iphone: 'On iPhone, notifications need Healix on the Home Screen: tap Share, then Add to Home Screen. Open Healix from there, sign in and turn them on.',
  insecure: 'This browser needs a secure (HTTPS) address for notifications.',
  unsupported: 'This browser cannot receive notifications. Update it, or try Chrome, Edge, Safari or Firefox.',
}

export default function NotificationToggle({ onChange }: { onChange: () => void }) {
  const { t } = useLanguage()
  const { user } = useAuth()
  const [state, setState] = useState<PushState>('off')
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    pushState().then(setState).catch(() => setState('unsupported')).finally(() => setBusy(false))
  }, [])

  async function change(on: boolean) {
    if (!user) return
    setBusy(true)
    setError('')
    try {
      if (on) await turnOnPush(user.id)
      else await turnOffPush()
      onChange()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setState(await pushState())
      setBusy(false)
    }
  }

  return (
    <div>
      <Toggle label={t('Notifications on this device')} hint={t(PUSH_HINTS[state])} checked={state === 'on'}
        disabled={busy || (state !== 'on' && state !== 'off')} onChange={(on) => void change(on)} />
      <ErrorNote message={error} />
    </div>
  )
}
