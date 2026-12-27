import { Plus, SendHorizontal, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import { ErrorNote, PageShell, errorText } from '../components/ui'
import { useLanguage } from '../i18n'
import type { ChatTurn, Conversation, Medicine } from '../types'

const QUESTIONS = ['What is {name} for?', 'Should I take {name} before or after food?', 'What are the common side effects of {name}?', 'What should I do if I forget a dose of {name}?']

export default function Assistant() {
  const { t } = useLanguage()
  const [meds, setMeds] = useState<Medicine[]>([])
  const [chosen, setChosen] = useState<number | null>(null)
  const [turns, setTurns] = useState<ChatTurn[]>([])
  const [conversation, setConversation] = useState<number | null>(null)
  const [saved, setSaved] = useState<Conversation[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const end = useRef<HTMLDivElement>(null)

  const loadSaved = useCallback(() => api.conversations().then(setSaved).catch(() => undefined), [])
  useEffect(() => {
    api.medicines().then((list) => { setMeds(list); setChosen(list[0]?.id ?? null) }).catch((e: unknown) => setError(errorText(e)))
    void loadSaved()
  }, [loadSaved])
  useEffect(() => { if (turns.length) end.current?.scrollIntoView({ block: 'nearest' }) }, [turns, busy])

  async function ask(message: string) {
    const question = message.trim()
    if (!question || busy) return
    setError('')
    setText('')
    setBusy(true)
    setTurns((all) => [...all, { role: 'user', text: question }])
    try {
      const { reply, conversation_id, ...meta } = await api.chat(question, conversation, chosen)
      setTurns((all) => [...all, { role: 'assistant', text: reply, ...meta }])
      setConversation(conversation_id)
      void loadSaved()
    } catch (e) {
      setTurns((all) => all.slice(0, -1))
      setText(question)
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  async function open(id: number) {
    setError('')
    try {
      setTurns((await api.conversation(id)).messages)
      setConversation(id)
    } catch (e) {
      setError(errorText(e))
    }
  }
  const fresh = () => { setTurns([]); setConversation(null); setError('') }
  async function remove() {
    if (conversation === null || !window.confirm(t('Delete this conversation?'))) return
    try {
      await api.deleteConversation(conversation)
      fresh()
      await loadSaved()
    } catch (e) {
      setError(errorText(e))
    }
  }

  const name = meds.find((m) => m.id === chosen)?.name
  return (
    <PageShell title={t('Medicine assistant')} intro={t('Ask about your medicines in Arabic or English. It explains; it does not replace your doctor or pharmacist.')}>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {meds.length > 0 && (
          <select className="input !w-auto max-w-full" aria-label={t('Ask about')} value={chosen ?? ''} onChange={(e) => setChosen(Number(e.target.value))}>
            {meds.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        )}
        {saved.length > 0 && (
          <select className="input !w-auto max-w-[14rem]" aria-label={t('Saved conversations')} value={conversation ?? ''} onChange={(e) => (e.target.value ? void open(Number(e.target.value)) : fresh())}>
            <option value="">{t('Saved conversations')}</option>
            {saved.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}
          </select>
        )}
        {turns.length > 0 && <button className="btn-quiet" onClick={fresh}><Plus size={17} aria-hidden="true" /> {t('New conversation')}</button>}
        {conversation !== null && <button className="btn-quiet !text-clay" aria-label={t('Delete this conversation')} onClick={() => void remove()}><Trash2 size={17} /></button>}
      </div>

      <section className="flex h-[min(38rem,68vh)] flex-col rounded-xl border border-line bg-white">
        <div className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-6" aria-live="polite">
          {turns.length === 0 && (
            <div>
              <p className="mb-3 text-ink-soft">{t(name ? 'Pick a question or type your own.' : 'Add your medicines first, then ask about them here.')}</p>
              {name && <div className="flex flex-col items-start gap-2">
                {QUESTIONS.map((q) => <button key={q} className="btn-secondary !h-auto text-start" disabled={busy} onClick={() => void ask(t(q, { name }))}>{t(q, { name })}</button>)}
              </div>}
            </div>
          )}
          {turns.map((m, i) => m.role === 'user' ? (
            <p key={i} dir="auto" className="ms-auto w-fit max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-ee-sm bg-sage-deep px-4 py-2.5 text-white">{m.text}</p>
          ) : (
            <div key={i} className={`w-fit max-w-[90%] rounded-2xl rounded-es-sm px-4 py-3 ${m.topic === 'emergency' ? 'bg-clay-soft text-clay' : 'bg-paper'}`}>
              {(m.interaction_risk === 'possible' || m.interaction_risk === 'serious') && (
                <p className="tag mb-2 bg-amber-soft text-amber">{t('Possible interaction. Confirm with a pharmacist.')}</p>
              )}
              <p dir="auto" className={`whitespace-pre-wrap ${m.topic === 'emergency' ? 'font-semibold' : ''}`}>{m.text}</p>
              {m.source === 'saved' && <p className="mt-1 text-sm text-ink-soft">{t('From saved information. The AI is not available right now.')}</p>}
              {m.references?.map((r) => (
                <a key={r.title} href={r.url} target="_blank" rel="noreferrer noopener" className="mt-1 block text-sm text-teal underline underline-offset-2">{r.title}</a>
              ))}
            </div>
          ))}
          {busy && <p className="text-ink-soft">{t('Thinking…')}</p>}
          <div ref={end} />
        </div>
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); void ask(text) }} className="border-t border-line p-3">
          <ErrorNote message={error} />
          <div className="flex gap-2">
            <input dir="auto" className="input" value={text} maxLength={1000} onChange={(e) => setText(e.target.value)} placeholder={t('Type your question…')} aria-label={t('Your question')} />
            <button className="btn-primary !px-4" disabled={busy || !text.trim()} aria-label={t('Send')}><SendHorizontal size={19} className="rtl:-scale-x-100" /></button>
          </div>
        </form>
      </section>
      <p className="mt-3 text-sm text-ink-soft">{t('General information, not personal medical advice. In an emergency, call your local emergency number.')}</p>
    </PageShell>
  )
}
