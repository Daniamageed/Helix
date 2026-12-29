import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import HomeDevice from '../components/HomeDevice'
import NotificationToggle from '../components/NotificationToggle'
import TestMessage from '../components/TestMessage'
import { ErrorNote, Field, Loading, PageShell, Toggle, errorText } from '../components/ui'
import { useLanguage } from '../i18n'
import { useWhen } from '../lib/time'
import type { NotificationLogRow, NotificationSettings } from '../types'

const STATUS: Record<string, string> = {
  queued: 'Waiting to send', sending: 'Sending', sent: 'Accepted by the provider', delivered: 'Delivered', read: 'Read',
  failed: 'Not sent', expired: 'Too late to send', cancelled: 'No longer needed', unknown: 'Not confirmed',
}
const CHANNEL: Record<string, string> = { push: 'Notification', whatsapp: 'WhatsApp', email: 'Email', telegram: 'Telegram', ntfy: 'ntfy' }

function WhatsAppSetup({ replies, onDone }: { replies: boolean; onDone: (s: NotificationSettings) => void }) {
  const { t } = useLanguage()
  const [phone, setPhone] = useState('')
  const [consent, setConsent] = useState(false)
  const [sentTo, setSentTo] = useState('')
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      if (sentTo) onDone(await api.verifyWhatsApp(code))
      else setSentTo((await api.startWhatsApp(phone)).number)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="mt-4 max-w-md space-y-4">
      {sentTo ? (
        <Field label={t('Code sent to {number}', { number: `\u2066${sentTo}\u2069` })} hint={t('6 digits. It works for 10 minutes.')}>
          <input className="input tracking-[0.3em]" dir="ltr" inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required autoFocus value={code} onChange={(e) => setCode(e.target.value)} />
        </Field>
      ) : (
        <>
          <Field label={t('WhatsApp number')} hint={t('With country code, or an Iraqi number like 0770 123 4567.')}>
            <input className="input" dir="ltr" type="tel" autoComplete="tel" required value={phone} onChange={(e) => setPhone(e.target.value)} />
          </Field>
          <label className="flex items-start gap-3 text-sm">
            <input type="checkbox" required className="mt-1 size-5 shrink-0 accent-sage-deep" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <span>{t(replies ? 'I agree to receive medicine reminders on this WhatsApp number. Messages include the medicine name and time. I can stop at any time here or by replying STOP.'
              : 'I agree to receive medicine reminders on this WhatsApp number. Messages include the medicine name and time. I can stop at any time on this page.')}</span>
          </label>
        </>
      )}
      <ErrorNote message={error} />
      <div className="flex gap-2">
        <button className="btn-primary" disabled={busy}>{t(sentTo ? 'Verify number' : 'Send code')}</button>
        {sentTo && <button type="button" className="btn-quiet" onClick={() => { setSentTo(''); setCode(''); setError('') }}>{t('Change number')}</button>}
      </div>
    </form>
  )
}

export default function Notifications() {
  const { t } = useLanguage()
  const when = useWhen()
  const [settings, setSettings] = useState<NotificationSettings | null>(null)
  const [log, setLog] = useState<NotificationLogRow[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    api.notificationSettings().then(setSettings).catch((e: unknown) => setError(errorText(e)))
    api.notificationLog().then((p) => setLog(p.items)).catch(() => undefined)
  }, [])

  async function save(action: Promise<NotificationSettings>) {
    setError('')
    try {
      setSettings(await action)
    } catch (e) {
      setError(errorText(e))
    }
  }
  const s = settings
  return (
    <PageShell title={t('Reminders')} intro={t('Choose where reminders reach you. They are sent by our server, even when this page is closed.')}>
      <ErrorNote message={error} />
      {!s ? !error && <Loading /> : (
        <div className="space-y-4">
          <section className="panel">
            {s.whatsapp_verified ? (
              <>
                <Toggle label={t('WhatsApp reminders')} hint={`\u2066${s.whatsapp_number}\u2069`} checked={s.whatsapp_enabled}
                  disabled={!s.whatsapp_enabled && !s.whatsapp_consent_at} onChange={(v) => void save(api.updateNotifications({ whatsapp_enabled: v }))} />
                {!s.whatsapp_consent_at && <p className="mt-2 text-sm text-amber">{t('You stopped these messages. Remove the number and add it again to restart.')}</p>}
                {!s.whatsapp_available && <p className="mt-2 text-sm text-amber">{t('WhatsApp is not configured on this server yet')}</p>}
                <button className="btn-quiet -ms-3 mt-2 !text-clay" onClick={() => void save(api.removeWhatsApp())}>{t('Remove number')}</button>
              </>
            ) : (
              <>
                <h2 className="font-semibold">{t('WhatsApp reminders')}</h2>
                {s.whatsapp_available ? <WhatsAppSetup replies={s.whatsapp_replies} onDone={setSettings} /> : <p className="mt-1 text-ink-soft">{t('WhatsApp is not configured on this server yet')}. {t('Use notifications or email for now.')}</p>}
              </>
            )}
            {s.whatsapp_test && <p className="mt-4 text-sm text-amber">{t('Test mode: messages reach only the phone that asked for the test key, 25 in all. If they stop arriving, send any message to that WhatsApp chat first. Replying STOP does not work here, so use this page to stop.')}</p>}
          </section>
          <section className="panel space-y-5">
            <NotificationToggle onChange={() => void save(api.notificationSettings())} />
            <Toggle label={t('Email reminders')} hint={t('Sent to your account email.')} checked={s.email_enabled} onChange={(v) => void save(api.updateNotifications({ email_enabled: v }))} />
            {(s.push_browsers > 0 || s.email_enabled) && <TestMessage />}
            <div className="max-w-xs">
              <Field label={t('Remind me again if I have not answered')}>
                <select className="input" value={s.followup_minutes} onChange={(e) => void save(api.updateNotifications({ followup_minutes: Number(e.target.value) }))}>
                  <option value={0}>{t('No')}</option>
                  {[10, 15, 20, 25].map((n) => <option key={n} value={n}>{t('After {n} minutes', { n })}</option>)}
                </select>
              </Field>
            </div>
          </section>
          <HomeDevice />
          <p className="text-sm text-ink-soft">{t('Messages can arrive late if your phone, your email provider or WhatsApp is offline. Do not rely on them alone for critical medicines.')}</p>
          <section>
            <h2 className="mb-3 mt-8 text-lg font-bold">{t('Recent reminders')}</h2>
            {log.length === 0 ? <p className="text-ink-soft">{t('No reminders sent yet.')}</p> : (
              <ul className="divide-y divide-line rounded-xl border border-line bg-white text-sm">
                {log.map((r) => (
                  <li key={r.id} className="flex flex-wrap items-baseline gap-x-4 gap-y-1 px-4 py-3 sm:px-5">
                    <span className="w-36 tabular-nums">{when(r.due_at)}</span>
                    <span className="flex-1 font-semibold" dir="auto">{r.name}</span>
                    <span className="text-ink-soft">{t(CHANNEL[r.channel] ?? r.channel)}</span>
                    <span className={r.status === 'failed' ? 'font-semibold text-clay' : ''}>{t(STATUS[r.status] ?? r.status)}{r.error_code && r.status === 'failed' ? ` (${r.error_code})` : ''}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </PageShell>
  )
}
