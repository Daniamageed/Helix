import { useEffect, useRef, useState } from 'react'
import { Clock, Pill } from 'lucide-react'
import { api } from '../api'
import type { Alert } from '../types'
import SeverityChip from './SeverityChip'
import { useLanguage } from '../i18n'
import { useTime } from '../lib/time'
import { ErrorNote, errorText } from './ui'
import { pushState, showSystemNotification } from '../notifications'

type AudioCtor = typeof AudioContext

// A short sound. Browsers may block it before the first click, so it is optional.
function beep(): void {
  try {
    const Ctor: AudioCtor | undefined =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: AudioCtor }).webkitAudioContext
    if (!Ctor) return
    const ctx = new Ctor()
    const osc = ctx.createOscillator()
    const gain = ctx.createGain()
    osc.type = 'sine'
    osc.frequency.value = 880
    gain.gain.value = 0.08
    osc.connect(gain)
    gain.connect(ctx.destination)
    osc.start()
    osc.stop(ctx.currentTime + 0.25)
    osc.onended = () => {
      void ctx.close()
    }
  } catch {
    /* optional */
  }
}

// Shows due doses above any page while the site is open. Messages (notifications, email, WhatsApp) come from the server.
export default function AlertCenter() {
  const { t } = useLanguage()
  const time = useTime()
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const notified = useRef(new Set<string>())
  const panel = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let cancelled = false
    const load = () =>
      api.alerts().then((list) => { if (!cancelled) setAlerts(list) }).catch(() => undefined)
    void load()
    const timer = setInterval(() => void load(), 15000)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [])

  const current = alerts[0]

  useEffect(() => {
    if (typeof Notification === 'undefined' || Notification.permission !== 'granted') return
    for (const alert of alerts) {
      const key = `${alert.id}:${alert.created_at}`
      if (notified.current.has(key)) continue
      notified.current.add(key)
      const isDose = alert.kind === 'dose'
      const body = isDose ? t('Time to take {name} ({dose}).', { name: alert.name ?? '', dose: alert.dose ?? '' }) : alert.text
      void (async () => {
        if (isDose && (await pushState()) === 'on') return // the server notifies this device itself
        await showSystemNotification(t(isDose ? 'Medicine reminder' : alert.title), body, `healix-${key}`)
      })().catch(() => {
        notified.current.delete(key)
      })
    }
  }, [alerts, t])

  useEffect(() => {
    if (!current) return
    panel.current?.focus()
    if (current.kind !== 'dose') return
    beep()
    const timer = setInterval(beep, 5000)
    return () => clearInterval(timer)
  }, [current?.id, current?.kind])

  if (!current) return null

  async function respond(action: (id: string) => Promise<unknown>) {
    if (!current || busy) return
    setBusy(true)
    setError('')
    try {
      await action(current.id)
      window.dispatchEvent(new Event('healix:doses'))
      setAlerts(await api.alerts())
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const isDose = current.kind === 'dose'
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-sage-dark/50 p-4 sm:items-center">
      <div ref={panel} tabIndex={-1} role="alertdialog" aria-modal="true" aria-labelledby="alert-title"
        className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl outline-none">
        <div className="mb-4 flex items-center gap-3">
          <span className="grid size-11 place-items-center rounded-full bg-mist text-sage-deep">
            {isDose ? <Pill size={22} /> : <Clock size={22} />}
          </span>
          <div>
            <h2 id="alert-title" className="text-lg font-bold">
              {isDose ? t('Time for {name}', { name: current.name ?? '' }) : t(current.title)}
            </h2>
            {isDose && <p className="text-ink-soft">{current.dose} · {current.due_at && time(current.due_at)}</p>}
          </div>
        </div>
        {isDose ? (
          <>
            {current.instructions && <p dir="auto" className="mb-3 font-semibold">{current.instructions}</p>}
            {current.benefits && <p dir="auto" className="mb-3">{current.benefits}</p>}
            {(current.severity === 'caution' || current.severity === 'serious') && (
              <>
                <SeverityChip severity={current.severity} />
                <ul className="mb-4 mt-2 list-disc space-y-1 ps-5 text-sm">
                  {current.warnings?.map((w) => <li key={w} dir="auto">{w}</li>)}
                </ul>
              </>
            )}
            <ErrorNote message={error} />
            <div className="mt-4 flex gap-2">
              <button className="btn-primary flex-1" disabled={busy} onClick={() => void respond(api.alertTaken)}>{t('Taken')}</button>
              <button className="btn-secondary flex-1" disabled={busy} onClick={() => void respond(api.alertSnooze)}>{t('Snooze 10 min')}</button>
            </div>
          </>
        ) : (
          <>
            <p className="mb-4">{t('Doses left for {item}. Time to get a new pack.', { item: current.text })}</p>
            <ErrorNote message={error} />
            <button className="btn-primary" disabled={busy} onClick={() => void respond(api.alertDismiss)}>{t('OK')}</button>
          </>
        )}
      </div>
    </div>
  )
}
