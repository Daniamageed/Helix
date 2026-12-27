import { useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { AuthFrame, TestInbox } from '../components/AuthFrame'
import { ErrorNote, errorText } from '../components/ui'
import { useLanguage } from '../i18n'

export default function VerifyNotice() {
  const { t } = useLanguage()
  const { user, setUser, logout } = useAuth()
  const [note, setNote] = useState('')
  const [error, setError] = useState('')

  async function run(action: () => Promise<void>) {
    setNote('')
    setError('')
    await action().catch((e: unknown) => setError(errorText(e)))
  }
  const check = () => run(async () => {
    const fresh = await api.me()
    if (fresh.email_verified) setUser(fresh)
    else setNote(t('Not verified yet. Open the link in the email first.'))
  })
  const resend = () => run(async () => {
    await api.resendVerification()
    setNote(t('We sent a new link.'))
  })

  return (
    <AuthFrame title={t('Check your email')}>
      <p className="mb-5">{t('We sent a link to {email}. Open it to start using Healix.', { email: user?.email ?? '' })}</p>
      <TestInbox />
      <ErrorNote message={error} />
      <p role="status" className="mb-3 text-sm font-semibold text-sage-deep">{note}</p>
      <div className="flex flex-wrap gap-2">
        <button className="btn-primary" onClick={() => void check()}>{t("I've opened it")}</button>
        <button className="btn-secondary" onClick={() => void resend()}>{t('Send again')}</button>
        <button className="btn-quiet" onClick={() => void logout()}>{t('Sign out')}</button>
      </div>
    </AuthFrame>
  )
}
