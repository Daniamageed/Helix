import { Link, Navigate, Route, Routes } from 'react-router-dom'
import { RequireUser } from './auth'
import AlertCenter from './components/AlertCenter'
import DashboardLayout from './components/DashboardLayout'
import Logo from './components/Logo'
import { useLanguage } from './i18n'
import Account from './pages/Account'
import Assistant from './pages/Assistant'
import DoctorOverview from './pages/DoctorOverview'
import DoctorPatient from './pages/DoctorPatient'
import { ForgotPassword, Login, Register, ResetPassword, VerifyEmail } from './pages/AuthPages'
import History from './pages/History'
import Landing from './pages/Landing'
import Medicines from './pages/Medicines'
import Notifications from './pages/Notifications'
import PatientOverview from './pages/PatientOverview'
import PatientProfile from './pages/PatientProfile'
import Privacy from './pages/Privacy'

function NotFound() {
  const { t } = useLanguage()
  return (
    <div className="mx-auto max-w-3xl px-5 py-8">
      <Logo />
      <h1 className="mb-2 mt-24 text-3xl font-bold">{t('Page not found')}</h1>
      <p className="mb-8 text-ink-soft">{t("This address doesn't lead anywhere.")}</p>
      <Link to="/" className="btn-primary">{t('Back to home')}</Link>
    </div>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="privacy" element={<Privacy />} />
      <Route path="login" element={<Login />} />
      <Route path="register" element={<Register />} />
      <Route path="forgot-password" element={<ForgotPassword />} />
      <Route path="reset-password" element={<ResetPassword />} />
      <Route path="verify-email" element={<VerifyEmail />} />

      <Route element={<RequireUser role="patient" />}>
        <Route path="patient" element={<><DashboardLayout role="patient" /><AlertCenter /></>}>
          <Route index element={<PatientOverview />} />
          <Route path="medicines" element={<Medicines />} />
          <Route path="assistant" element={<Assistant />} />
          <Route path="history" element={<History />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="profile" element={<PatientProfile />} />
          <Route path="account" element={<Account />} />
        </Route>
      </Route>

      <Route element={<RequireUser role="clinician" />}>
        <Route path="doctor" element={<DashboardLayout role="clinician" />}>
          <Route index element={<DoctorOverview />} />
          <Route path="patients/:id" element={<DoctorPatient />} />
          <Route path="account" element={<Account />} />
        </Route>
      </Route>

      {/* Addresses from earlier versions */}
      <Route path="login/*" element={<Navigate to="/login" replace />} />
      <Route path="medicines" element={<Navigate to="/patient/medicines" replace />} />
      <Route path="history" element={<Navigate to="/patient/history" replace />} />
      <Route path="clinician" element={<Navigate to="/doctor" replace />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  )
}
