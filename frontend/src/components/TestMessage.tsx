import { useState } from 'react'
import { api } from '../api'
import { useLanguage } from '../i18n'
import { ErrorNote, errorText } from './ui'

/** Sends a message right now, so nobody has to wait for a dose to see that it works. */
export default function TestMessage() {
  const { t } = useLanguage()
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState<{ push: boolean; email: boolean } | null>(null)
  const [error, setError] = useState('')

  async function send() {
    setBusy(true)
    setSent(null)
    setError('')
    try {
      setSent(await api.testMessage())
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <button type="button" className="btn-secondary" disabled={busy} onClick={() => void send()}>{t('Send a test message')}</button>
      <div role="status" className="mt-2 space-y-1 text-sm text-ink-soft empty:hidden">
        {sent?.push && <p>{t('Sent. Look at the notifications of your device.')}</p>}
        {sent?.email && <p>{t('Sent to your email. If it is not in the inbox, look in Spam.')}</p>}
      </div>
      <ErrorNote message={error} />
    </div>
  )
}
