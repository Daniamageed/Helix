import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { api, restoreSession, setSignedOutHandler } from './api'
import { Loading } from './components/ui'
import { useLanguage } from './i18n'
import { syncPush, turnOffPush } from './notifications'
import VerifyNotice from './pages/VerifyNotice'
import type { Role, User } from './types'

interface AuthValue {
  user: User | null
  ready: boolean
  setUser: (user: User | null) => void
  login: (email: string, password: string) => Promise<User>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)
  const { setLanguage } = useLanguage()

  useEffect(() => {
    setSignedOutHandler(() => setUser(null))
    restoreSession()
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setReady(true))
  }, [])

  const verifiedId = user?.email_verified ? user.id : null
  useEffect(() => {
    if (verifiedId !== null) void syncPush(verifiedId).catch(() => undefined)
  }, [verifiedId])

  const login = useCallback(
    async (email: string, password: string) => {
      const next = await api.login(email, password)
      setLanguage(next.language)
      setUser(next)
      return next
    },
    [setLanguage],
  )
  const logout = useCallback(async () => {
    await turnOffPush().catch(() => undefined) // the next person on this device must not see the reminders
    await api.logout()
    setUser(null)
  }, [])

  const value = useMemo(() => ({ user, ready, setUser, login, logout }), [user, ready, login, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider')
  return value
}

export const homeFor = (role: Role) => (role === 'clinician' ? '/doctor' : '/patient')

/** Keeps people on the right pages. The server checks every request again; this is only navigation. */
export function RequireUser({ role }: { role: 'patient' | 'clinician' }) {
  const { user, ready } = useAuth()
  const location = useLocation()
  if (!ready) return <Loading />
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (!user.email_verified) return <VerifyNotice />
  if ((user.role === 'clinician') !== (role === 'clinician')) return <Navigate to={homeFor(user.role)} replace />
  return <Outlet />
}
