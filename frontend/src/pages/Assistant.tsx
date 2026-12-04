import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api, backendMode } from '../api'
import PageShell from '../components/PageShell'
import { ErrorNote, cardClass, errorText, inputClass, primaryBtn } from '../components/ui'
import type { ChatMessage, Medicine } from '../types'

interface Bubble extends ChatMessage {
  offline?: boolean
}

const DISCLAIMER = 'هذي معلومات عامة، وإذا عندك شك اسألي الطبيب أو الصيدلاني.'

export default function Assistant() {
  const [meds, setMeds] = useState<Medicine[]>([])
  const [messages, setMessages] = useState<Bubble[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const endRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    api
      .medicines()
      .then(setMeds)
      .catch((e: unknown) => setError(errorText(e)))
  }, [])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, busy])

  async function send(message: string, medicineId?: number) {
    const q = message.trim()
    if (!q || busy) return
    setError('')
    const history: ChatMessage[] = messages.map(({ role, text: t }) => ({ role, text: t }))
    setMessages((m) => [...m, { role: 'user', text: q }])
    setText('')
    setBusy(true)
    try {
      const res = await api.chat(q, history, medicineId)
      setMessages((m) => [
        ...m,
        { role: 'assistant', text: res.reply, offline: res.source === 'offline' },
      ])
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    void send(text)
  }

  return (
    <PageShell
      title="Medicine assistant"
      intro="Forgot what a medicine is for? Tap it below or type your question. Answers are short and simple."
    >
      {!backendMode && (
        <ErrorNote message="The assistant needs the backend. Set VITE_USE_BACKEND=true and start FastAPI." />
      )}

      {meds.length > 0 && (
        <div className="mb-4 flex flex-wrap gap-2" aria-label="Your medicines">
          {meds.map((m) => (
            <button
              key={m.id}
              type="button"
              disabled={busy || !backendMode}
              onClick={() => void send(`شنو هو دواء ${m.name}؟ ولشنو أستخدمه؟`, m.id)}
              className="rounded-full border border-navy-600 bg-navy-800 px-4 py-2 text-sm text-navy-100 transition-colors hover:bg-navy-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {m.name}
            </button>
          ))}
        </div>
      )}

      <div className={`${cardClass} flex min-h-[320px] flex-col`}>
        <div className="flex-1 space-y-3 overflow-y-auto pr-1" style={{ maxHeight: '55vh' }}>
          {messages.length === 0 && (
            <p className="text-sm text-navy-400">
              {meds.length > 0
                ? 'Tap one of your medicines above, or ask a question.'
                : 'Add your medicines first, then ask about them here.'}
            </p>
          )}
          {messages.map((m, i) => (
            <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <p
                dir="auto"
                className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                  m.role === 'user' ? 'bg-navy-600 text-white' : 'bg-navy-700 text-navy-100'
                }`}
              >
                {m.text}
                {m.offline && (
                  <span className="mt-1 block text-xs text-amber-200">
                    (saved info, the AI is not available now)
                  </span>
                )}
              </p>
            </div>
          ))}
          {busy && <p className="text-sm text-navy-400">Thinking…</p>}
          <div ref={endRef} />
        </div>

        <ErrorNote message={error} />

        <form onSubmit={onSubmit} className="mt-4 flex gap-2">
          <input
            dir="auto"
            className={inputClass}
            value={text}
            maxLength={500}
            onChange={(e) => setText(e.target.value)}
            placeholder="اكتبي سؤالج هنا…"
            aria-label="Your question"
            disabled={!backendMode}
          />
          <button className={primaryBtn} disabled={busy || !text.trim() || !backendMode}>
            Send
          </button>
        </form>
      </div>

      <p dir="auto" className="mt-3 text-xs text-navy-400">
        {DISCLAIMER}
      </p>
    </PageShell>
  )
}
