import { Bell, CalendarCheck, HeartPulse, History, LogOut, MessageCircle, Pill, UserRound, UsersRound } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth'
import { useLanguage } from '../i18n'
import LanguageToggle from './LanguageToggle'
import Logo from './Logo'

const nav = {
  patient: [
    { label: 'Today', to: '/patient', icon: CalendarCheck, end: true },
    { label: 'Medicines', to: '/patient/medicines', icon: Pill },
    { label: 'Assistant', to: '/patient/assistant', icon: MessageCircle },
    { label: 'History', to: '/patient/history', icon: History },
    { label: 'Reminders', to: '/patient/notifications', icon: Bell },
    { label: 'Health profile', to: '/patient/profile', icon: HeartPulse },
    { label: 'Account', to: '/patient/account', icon: UserRound },
  ],
  clinician: [
    { label: 'Patients', to: '/doctor', icon: UsersRound, end: true },
    { label: 'Account', to: '/doctor/account', icon: UserRound },
  ],
}

export default function DashboardLayout({ role }: { role: 'patient' | 'clinician' }) {
  const { t } = useLanguage()
  const { user, logout } = useAuth()
  const { pathname } = useLocation()
  const menu = useRef<HTMLElement>(null)
  useEffect(() => { // on phones the menu scrolls sideways: keep the current page in view
    menu.current?.querySelector('[aria-current=page]')?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'instant' })
  }, [pathname])
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[248px_1fr]">
      <aside className="border-line bg-white max-lg:sticky max-lg:top-0 max-lg:z-20 max-lg:border-b lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:border-e lg:p-4">
        <div className="flex items-center justify-between px-4 py-2 lg:px-2 lg:py-3">
          <Logo to={nav[role][0].to} />
          <div className="flex items-center lg:hidden">
            <LanguageToggle />
            <button className="btn-quiet" onClick={() => void logout()} aria-label={t('Sign out')}><LogOut size={18} /></button>
          </div>
        </div>
        <nav ref={menu} aria-label={t('Main')} className="flex gap-1 overflow-x-auto px-3 pb-2 lg:mt-4 lg:flex-col lg:overflow-visible lg:px-0">
          {nav[role].map(({ label, to, icon: Icon, ...rest }) => (
            <NavLink key={to} to={to} end={'end' in rest}
              className={({ isActive }) =>
                `flex min-h-11 shrink-0 items-center gap-3 rounded-lg px-3 text-sm font-semibold transition-colors ${
                  isActive ? 'bg-mist text-ink' : 'text-ink-soft hover:bg-paper hover:text-ink'}`}>
              <Icon size={19} strokeWidth={1.8} aria-hidden="true" />
              {t(label)}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto hidden border-t border-line pt-3 lg:block">
          <p className="truncate px-3 text-sm font-semibold">{user?.full_name || user?.email}</p>
          <div className="mt-1 flex justify-between">
            <LanguageToggle />
            <button className="btn-quiet" onClick={() => void logout()}>
              <LogOut size={16} aria-hidden="true" /> {t('Sign out')}
            </button>
          </div>
        </div>
      </aside>
      <main className="mx-auto w-full min-w-0 max-w-5xl px-4 py-6 sm:px-8 sm:py-10">
        <Outlet />
      </main>
    </div>
  )
}
