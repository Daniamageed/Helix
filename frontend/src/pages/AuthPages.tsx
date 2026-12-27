import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { homeFor, useAuth } from '../auth'
import { AuthFrame, TestInbox } from '../components/AuthFrame'
import { ErrorNote, Field, Loading, errorText, PasswordInput } from '../components/ui'
import { useLanguage } from '../i18n'
import { deviceZone } from '../lib/time'

const link = 'font-semibold text-sage-deep underline underline-offset-4'

function useSubmit(action: () => Promise<void>) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, submit }
}

/** The one-time token arrives in the URL fragment. Read it once, then clear it from the address bar. */
function useLinkToken() {
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('token') ?? '')
  useEffect(() => {
    if (window.location.hash) window.history.replaceState(null, '', window.location.pathname)
  }, [])
  return token
}

function EmailInput({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const { t } = useLanguage()
  return (
    <Field label={t('Email address')}>
      <input className="input" type="email" dir="ltr" autoComplete="email" required value={value} onChange={(e) => onChange(e.target.value)} />
    </Field>
  )
}

function NewPassword({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const { t } = useLanguage()
  return (
    <Field label={t('Password')} hint={t('At least 10 characters. A short sentence works well.')}>
      <PasswordInput value={value} onChange={onChange} isNew />
    </Field>
  )
}

export function Login() {
  const { t } = useLanguage()
  const { user, ready, login } = useAuth()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { busy, error, submit } = useSubmit(async () => {
    const next = await login(email, password)
    const home = homeFor(next.role)
    navigate(from?.startsWith(home) ? from : home, { replace: true })
  })
  if (!ready) return <Loading />
  if (user) return <Navigate to={homeFor(user.role)} replace />
  return (
    <AuthFrame title={t('Sign in')} intro={t('Your medicines and reminders, in one place.')}>
      <form onSubmit={submit} className="space-y-4">
        <EmailInput value={email} onChange={setEmail} />
        <Field label={t('Password')}>
          <PasswordInput value={password} onChange={setPassword} />
        </Field>
        <ErrorNote message={error} />
        <button className="btn-primary w-full" disabled={busy}>{t(busy ? 'Signing in…' : 'Sign in')}</button>
      </form>
      <div className="mt-6 flex flex-wrap justify-between gap-3 text-sm">
        <Link to="/forgot-password" className={link}>{t('Forgot your password?')}</Link>
        <Link to="/register" className={link}>{t('Create an account')}</Link>
      </div>
    </AuthFrame>
  )
}

export function Register() {
  const { t, language } = useLanguage()
  const { user } = useAuth()
  const [form, setForm] = useState({ full_name: '', email: '', password: '', role: 'patient' })
  const [done, setDone] = useState(false)
  const { busy, error, submit } = useSubmit(async () => {
    await api.register({ ...form, language, timezone: deviceZone() })
    setDone(true)
  })
  if (user) return <Navigate to={homeFor(user.role)} replace />
  if (done) {
    return (
      <AuthFrame title={t('Check your email')}>
        <p className="mb-5">{t('We sent a link to {email}. Open it to start using Healix.', { email: form.email })}</p>
        <TestInbox />
        <Link to="/login" className="btn-primary">{t('Go to sign in')}</Link>
      </AuthFrame>
    )
  }
  return (
    <AuthFrame title={t('Create your account')} intro={t('Free, and your information stays yours.')}>
      <form onSubmit={submit} className="space-y-4">
        <fieldset>
          <legend className="mb-1.5 text-sm font-semibold">{t('I am')}</legend>
          <div className="grid grid-cols-2 gap-2">
            {[['patient', 'Taking medicines'], ['clinician', 'A doctor or nurse']].map(([role, label]) => (
              <label key={role} className="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-[#C5CFC7] px-3 py-2 text-sm font-semibold has-[:checked]:border-sage-deep has-[:checked]:bg-mist">
                <input type="radio" name="role" className="accent-sage-deep" checked={form.role === role}
                  onChange={() => setForm({ ...form, role })} />
                {t(label)}
              </label>
            ))}
          </div>
        </fieldset>
        <Field label={t('Name')}>
          <input className="input" autoComplete="name" maxLength={120} required value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
        </Field>
        <EmailInput value={form.email} onChange={(email) => setForm({ ...form, email })} />
        <NewPassword value={form.password} onChange={(password) => setForm({ ...form, password })} />
        <ErrorNote message={error} />
        <p className="text-sm text-ink-soft">
          {t('Read how we handle your information:')} <Link to="/privacy" className={link}>{t('Privacy policy')}</Link>
        </p>
        <button className="btn-primary w-full" disabled={busy}>{t(busy ? 'Creating…' : 'Create account')}</button>
      </form>
      <p className="mt-6 text-sm">
        {t('Already have an account?')} <Link to="/login" className={link}>{t('Sign in')}</Link>
      </p>
    </AuthFrame>
  )
}

export function ForgotPassword() {
  const { t } = useLanguage()
  const [email, setEmail] = useState('')
  const [done, setDone] = useState(false)
  const { busy, error, submit } = useSubmit(async () => {
    await api.forgotPassword(email)
    setDone(true)
  })
  return (
    <AuthFrame title={t('Reset your password')}>
      {done ? (
        <>
          <p className="mb-5">{t('If {email} has an account, a reset link is on its way. It works for 30 minutes.', { email })}</p>
          <TestInbox />
        </>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <EmailInput value={email} onChange={setEmail} />
          <ErrorNote message={error} />
          <button className="btn-primary w-full" disabled={busy}>{t('Send reset link')}</button>
        </form>
      )}
      <p className="mt-6 text-sm"><Link to="/login" className={link}>{t('Back to sign in')}</Link></p>
    </AuthFrame>
  )
}

export function ResetPassword() {
  const { t } = useLanguage()
  const { setUser } = useAuth()
  const token = useLinkToken()
  const [password, setPassword] = useState('')
  const [done, setDone] = useState(false)
  const { busy, error, submit } = useSubmit(async () => {
    await api.resetPassword(token, password)
    setUser(null)
    setDone(true)
  })
  return (
    <AuthFrame title={t('Choose a new password')}>
      {done ? (
        <>
          <p className="mb-5">{t('Your password was changed. All devices were signed out.')}</p>
          <Link to="/login" className="btn-primary">{t('Go to sign in')}</Link>
        </>
      ) : token ? (
        <form onSubmit={submit} className="space-y-4">
          <NewPassword value={password} onChange={setPassword} />
          <ErrorNote message={error} />
          <button className="btn-primary w-full" disabled={busy}>{t('Save password')}</button>
        </form>
      ) : (
        <p>{t('This link is invalid or has expired')}. <Link to="/forgot-password" className={link}>{t('Send reset link')}</Link></p>
      )}
    </AuthFrame>
  )
}

export function VerifyEmail() {
  const { t } = useLanguage()
  const { user, setUser } = useAuth()
  const token = useLinkToken()
  const [state, setState] = useState<'working' | 'done' | string>('working')
  const started = useRef(false)
  useEffect(() => {
    if (started.current) return          // the link is single-use; never send it twice
    started.current = true
    api.verifyEmail(token || 'missing-token-placeholder')
      .then(() => setState('done'))
      .catch((e: unknown) => setState(errorText(e)))
  }, [token])
  useEffect(() => {
    if (state === 'done' && user && !user.email_verified) setUser({ ...user, email_verified: true })
  }, [state, user, setUser])
  return (
    <AuthFrame title={t(state === 'done' ? 'Your email is verified' : 'Verifying your email')}>
      {state === 'working' ? <p>{t('One moment…')}</p> : state === 'done' ? (
        <Link to={user ? homeFor(user.role) : '/login'} className="btn-primary">{t('Continue')}</Link>
      ) : (
        <>
          <ErrorNote message={state} />
          <p>{t('Sign in to ask for a new link.')} <Link to="/login" className={link}>{t('Sign in')}</Link></p>
        </>
      )}
    </AuthFrame>
  )
}
