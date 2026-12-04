import { Link, Navigate, Route, Routes } from 'react-router-dom'
import AlertCenter from './components/AlertCenter'
import AppBackground from './components/AppBackground'
import DashboardLayout from './components/DashboardLayout'
import Logo from './components/Logo'
import { primaryBtn } from './components/ui'
import Assistant from './pages/Assistant'
import DoctorDoses from './pages/DoctorDoses'
import DoctorOverview from './pages/DoctorOverview'
import History from './pages/History'
import Landing from './pages/Landing'
import Medicines from './pages/Medicines'
import PatientOverview from './pages/PatientOverview'
import PatientProfile from './pages/PatientProfile'

function NotFound() {
  return (
    <div className="relative min-h-screen bg-navy-900 text-navy-100">
      <AppBackground />
      <div className="relative z-10 mx-auto max-w-3xl px-5 py-6 sm:px-8">
        <Logo />
        <h1 className="mt-24 mb-2 text-3xl font-medium tracking-tight">Page not found</h1>
        <p className="mb-8 text-sm text-navy-400">This address doesn&apos;t lead anywhere.</p>
        <Link to="/" className={`${primaryBtn} inline-block`}>
          Back to home
        </Link>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <>
      <Routes>
        <Route path="/" element={<Landing />} />

        <Route path="patient" element={<DashboardLayout role="patient" />}>
          <Route index element={<PatientOverview />} />
          <Route path="medicines" element={<Medicines />} />
          <Route path="assistant" element={<Assistant />} />
          <Route path="history" element={<History />} />
          <Route path="profile" element={<PatientProfile />} />
        </Route>

        <Route path="doctor" element={<DashboardLayout role="doctor" />}>
          <Route index element={<DoctorOverview />} />
          <Route path="doses" element={<DoctorDoses />} />
        </Route>

        {/* روابط قديمة */}
        <Route path="medicines" element={<Navigate to="/patient/medicines" replace />} />
        <Route path="history" element={<Navigate to="/patient/history" replace />} />
        <Route path="clinician" element={<Navigate to="/doctor" replace />} />

        <Route path="*" element={<NotFound />} />
      </Routes>
      {/* نافذة التنبيه تطلع فوق أي صفحة */}
      <AlertCenter />
    </>
  )
}
