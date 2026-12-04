import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Stethoscope, User } from 'lucide-react'
import Logo from '../components/Logo'
import './Landing.css'

const BG_IMAGE = '/hospital-clean.jpg'

type Tab = 'pro' | 'patient'

// نصوص التبويبين + وين يروح كل زر (لوحة المريض /patient ولوحة الطبيب والممرض /doctor).
const CONTENT: Record<
  Tab,
  {
    eyebrow: string
    title: string[]
    body: string
    getStarted: string
    learnMore: string
  }
> = {
  pro: {
    eyebrow: 'Better care. Together.',
    title: ['Smarter Tools for', 'Healthcare Professionals', 'and Patients'],
    body: 'See at a glance whether your patients are taking their medicines on time, spot missed doses early, and support them with reminders that explain what each medicine is for.',
    getStarted: '/doctor',
    learnMore: '/doctor/doses',
  },
  patient: {
    eyebrow: 'Better care. Together.',
    title: ['Your Medicines,', 'Clear and Close', 'to You'],
    body: 'Healix reminds you when to take each medicine, explains what it is for, and checks it against your health profile, so you always know what to take and why.',
    getStarted: '/patient',
    learnMore: '/patient/medicines',
  },
}

export default function Landing() {
  const [tab, setTab] = useState<Tab>('pro')
  const c = CONTENT[tab]

  return (
    <div className="hx">
      <div className="hx-bg" style={{ backgroundImage: `url(${BG_IMAGE})` }} />
      <div className="hx-shade" />

      <header className="hx-header">
        <Logo />

        <div className="hx-tabs" role="tablist" aria-label="Choose your view">
          <button
            role="tab"
            aria-selected={tab === 'pro'}
            className={tab === 'pro' ? 'on' : ''}
            onClick={() => setTab('pro')}
          >
            <Stethoscope size={22} strokeWidth={1.5} />
            For Doctors &amp; Nurses
          </button>
          <button
            role="tab"
            aria-selected={tab === 'patient'}
            className={tab === 'patient' ? 'on' : ''}
            onClick={() => setTab('patient')}
          >
            <User size={22} strokeWidth={1.5} />
            For Patients
          </button>
        </div>
      </header>

      <main className="hx-hero">
        <div className="hx-copy" key={tab}>
          <p className="hx-eyebrow">{c.eyebrow}</p>
          <h1>
            {c.title.map((line) => (
              <span key={line}>{line}</span>
            ))}
          </h1>
          <p className="hx-body">{c.body}</p>

          <div className="hx-cta">
            <Link to={c.getStarted} className="hx-btn primary">
              Get Started <ArrowRight size={20} strokeWidth={1.8} />
            </Link>
            <Link to={c.learnMore} className="hx-btn ghost">
              Learn More
            </Link>
          </div>
        </div>
      </main>
    </div>
  )
}
