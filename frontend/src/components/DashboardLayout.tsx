import { Link, NavLink, Outlet } from 'react-router-dom'
import {
  ArrowLeft,
  ClipboardList,
  History as HistoryIcon,
  LayoutDashboard,
  MessageCircle,
  Pill,
  User,
} from 'lucide-react'
import AppBackground from './AppBackground'
import Logo from './Logo'

type Role = 'patient' | 'doctor'

const roles = {
  patient: {
    title: 'Patient dashboard',
    switchTo: { label: 'Doctor view', to: '/doctor' },
    nav: [
      { label: 'Overview', to: '/patient', icon: LayoutDashboard, end: true },
      { label: 'Medicines', to: '/patient/medicines', icon: Pill, end: false },
      { label: 'Assistant', to: '/patient/assistant', icon: MessageCircle, end: false },
      { label: 'History', to: '/patient/history', icon: HistoryIcon, end: false },
      { label: 'Health profile', to: '/patient/profile', icon: User, end: false },
    ],
  },
  doctor: {
    title: 'Doctor & nurse dashboard',
    switchTo: { label: 'Patient view', to: '/patient' },
    nav: [
      { label: 'Overview', to: '/doctor', icon: LayoutDashboard, end: true },
      { label: 'Dose log', to: '/doctor/doses', icon: ClipboardList, end: false },
    ],
  },
} as const

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `flex shrink-0 items-center gap-3 rounded-xl px-4 py-2.5 text-sm transition-colors ${
    isActive ? 'bg-navy-600 text-white' : 'text-navy-100/80 hover:bg-navy-700 hover:text-white'
  }`

const pill =
  'rounded-full border border-navy-600 bg-navy-800 px-4 py-2 text-sm text-navy-100 transition-colors hover:bg-navy-700'

export default function DashboardLayout({ role }: { role: Role }) {
  const cfg = roles[role]

  return (
    <div className="relative min-h-screen w-full bg-navy-900 text-navy-100">
      <AppBackground />

      <div className="relative z-10 mx-auto max-w-6xl px-5 py-6 sm:px-8">
        <header className="mb-6 flex flex-wrap items-center justify-between gap-4">
          <Logo />
          <div className="flex flex-wrap items-center gap-2">
            <span className="hidden text-sm text-navy-400 md:inline">{cfg.title}</span>
            <Link to={cfg.switchTo.to} className={pill}>
              {cfg.switchTo.label}
            </Link>
            <Link to="/" className={`${pill} inline-flex items-center gap-2`}>
              <ArrowLeft size={16} />
              Home
            </Link>
          </div>
        </header>

        <div className="lg:grid lg:grid-cols-[230px_1fr] lg:items-start lg:gap-8">
          <nav
            aria-label={cfg.title}
            className="mb-6 flex gap-1 overflow-x-auto rounded-2xl border border-navy-700/60 bg-navy-800 p-2 shadow-[0_10px_30px_-12px_rgba(0,0,0,0.6)] lg:sticky lg:top-6 lg:mb-0 lg:flex-col lg:overflow-visible"
          >
            {cfg.nav.map(({ label, to, icon: Icon, end }) => (
              <NavLink key={to} to={to} end={end} className={linkClass}>
                <Icon size={18} strokeWidth={1.6} />
                {label}
              </NavLink>
            ))}
          </nav>

          <main className="min-w-0 pb-16">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  )
}
