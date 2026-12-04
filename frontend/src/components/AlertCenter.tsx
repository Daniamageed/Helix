import { useEffect, useState } from 'react'
import { Clock, Pill } from 'lucide-react'
import { api } from '../api'
import type { Alert } from '../types'
import SeverityChip from './SeverityChip'
import { secondaryBtn, primaryBtn } from './ui'

type AudioCtor = typeof AudioContext

// صوت تنبيه قصير. المتصفح ممكن يمنعه قبل أول ضغطة على الصفحة، فهو اختياري.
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
    /* الصوت اختياري */
  }
}

// يسحب التنبيهات من الـ backend كل 5 ثواني ويعرضها فوق أي صفحة.
export default function AlertCenter() {
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    const load = async () => {
      try {
        const list = await api.alerts()
        if (!cancelled) setAlerts(list)
      } catch {
        /* السيرفر مطفي: نتجاهل ونعيد المحاولة */
      }
    }
    void load()
    const timer = setInterval(load, 5000)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [])

  const current = alerts[0]

  useEffect(() => {
    if (!current || current.kind !== 'dose') return
    beep()
    const timer = setInterval(beep, 3000)
    return () => clearInterval(timer)
  }, [current?.id, current?.kind])

  if (!current) return null

  async function respond(action: 'taken' | 'snooze' | 'dismiss') {
    if (!current || busy) return
    setBusy(true)
    try {
      if (action === 'taken') await api.alertTaken(current.id)
      else if (action === 'snooze') await api.alertSnooze(current.id, 10)
      else await api.alertDismiss(current.id)
    } catch {
      /* ممكن انحل من جهاز ثاني: نكمل ونحدّث القائمة */
    }
    try {
      setAlerts(await api.alerts())
    } catch {
      setAlerts((prev) => prev.filter((a) => a.id !== current.id))
    }
    setBusy(false)
  }

  const isDose = current.kind === 'dose'

  return (
    <div
      role="alertdialog"
      aria-modal="true"
      aria-labelledby="alert-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-navy-900/80 p-4"
    >
      <div className="w-full max-w-md rounded-2xl border border-navy-600 bg-navy-800 p-6 text-navy-100 shadow-2xl">
        <div className="flex items-center gap-3 mb-4">
          <span className="grid place-items-center size-10 rounded-full bg-navy-700">
            {isDose ? <Pill size={20} /> : <Clock size={20} />}
          </span>
          <div>
            <h2 id="alert-title" className="text-lg font-medium leading-tight">
              {current.title}
            </h2>
            {isDose && <p className="text-sm text-navy-400">{current.dose}</p>}
          </div>
        </div>

        {isDose ? (
          <>
            {current.benefits && (
              <p dir="auto" className="text-sm text-navy-100 leading-relaxed mb-3">
                {current.benefits}
              </p>
            )}
            {current.severity && current.severity !== 'info' && (
              <div className="mb-3">
                <SeverityChip severity={current.severity} />
              </div>
            )}
            {current.warnings && current.warnings.length > 0 && (
              <ul dir="auto" className="text-sm text-navy-100/80 list-disc ps-5 mb-4 space-y-1">
                {current.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            )}
            <div className="flex gap-2 mt-2">
              <button className={`${primaryBtn} flex-1`} disabled={busy} onClick={() => respond('taken')}>
                Taken
              </button>
              <button className={`${secondaryBtn} flex-1`} disabled={busy} onClick={() => respond('snooze')}>
                Snooze 10 min
              </button>
            </div>
          </>
        ) : (
          <>
            <p dir="auto" className="text-sm text-navy-100 leading-relaxed mb-4">
              {current.text}
            </p>
            <button className={primaryBtn} disabled={busy} onClick={() => respond('dismiss')}>
              OK
            </button>
          </>
        )}
      </div>
    </div>
  )
}
