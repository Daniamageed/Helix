import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import { useLanguage } from '../i18n'
import { useWhen } from '../lib/time'
import type { Device } from '../types'
import { ErrorNote, Field, errorText } from './ui'

/** The ESP32 alarm: a screen and a buzzer that ring when a dose is due. */
export default function HomeDevice() {
  const { t } = useLanguage()
  const when = useWhen()
  const [devices, setDevices] = useState<Device[]>([])
  const [name, setName] = useState('')
  const [key, setKey] = useState('')
  const [copied, setCopied] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let open = true
    const load = () => api.devices().then((d) => { if (open) setDevices(d) }).catch(() => undefined)
    void load()
    const timer = setInterval(() => void load(), 15000)
    return () => { open = false; clearInterval(timer) }
  }, [])

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    await action().catch((e: unknown) => setError(errorText(e)))
    setBusy(false)
  }
  const add = (e: FormEvent) => {
    e.preventDefault()
    void run(async () => {
      const made = await api.addDevice(name)
      setDevices(made.devices)
      setKey(made.key)
      setCopied(false)
      setName('')
    })
  }
  const remove = (id: number) => {
    if (window.confirm(t('Remove this device? It will stop ringing.'))) void run(async () => { setDevices(await api.removeDevice(id)); setKey('') })
  }

  return (
    <section className="panel">
      <h2 className="font-semibold">{t('Home device')}</h2>
      <p className="mt-1 text-ink-soft">{t('An ESP32 with a screen and a buzzer. It rings when a dose is due, and its button records the dose.')}</p>
      {devices.length > 0 && (
        <ul className="mt-3 divide-y divide-line">
          {devices.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2">
              <span className="flex-1 font-semibold" dir="auto">{d.name}</span>
              <span className={`text-sm ${d.online ? 'font-semibold text-sage-deep' : 'text-ink-soft'}`}>
                {d.online ? t('Connected') : d.last_seen_at ? t('Last seen {time}', { time: when(d.last_seen_at) }) : t('Not connected yet')}
              </span>
              <button className="btn-quiet !text-clay" disabled={busy} onClick={() => remove(d.id)}>{t('Remove')}</button>
            </li>
          ))}
        </ul>
      )}
      {key && (
        <div role="status" className="mt-4 rounded-lg bg-mist p-4">
          <p className="mb-2 text-sm font-semibold">{t('Copy this key into config.h now. It is not shown again.')}</p>
          <code dir="ltr" className="mb-3 block select-all break-all rounded-lg bg-white px-3 py-2 text-sm">{key}</code>
          <button className="btn-secondary" onClick={() => void navigator.clipboard.writeText(key).then(() => setCopied(true)).catch(() => undefined)}>{t(copied ? 'Copied' : 'Copy key')}</button>
        </div>
      )}
      <form onSubmit={add} className="mt-4 flex max-w-md flex-wrap items-end gap-2">
        <div className="min-w-48 flex-1">
          <Field label={t('Device name')}><input className="input" dir="auto" required maxLength={40} value={name} onChange={(e) => setName(e.target.value)} /></Field>
        </div>
        <button className="btn-primary" disabled={busy}>{t('Add device')}</button>
      </form>
      <ErrorNote message={error} />
    </section>
  )
}
