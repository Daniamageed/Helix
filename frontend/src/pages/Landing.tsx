import { Check, CheckCheck } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { homeFor, useAuth } from '../auth'
import LanguageToggle from '../components/LanguageToggle'
import Logo from '../components/Logo'
import { useLanguage } from '../i18n'

function WhatsAppMessage({ className = '' }: { className?: string }) {
  const { t } = useLanguage()
  return (
    <figure className={`rounded-xl rounded-ss-sm border border-line bg-white p-4 text-sm shadow-[0_12px_32px_-12px_rgba(38,52,44,0.35)] ${className}`}>
      <p className="font-bold">{t('Medication Reminder')}</p>
      <p className="mt-1">{t("It's time to take your Vitamin D.")}</p>
      <p>{t('Scheduled time: 08:00 AM.')}</p>
      <p>{t('Please follow your prescribed instructions.')}</p>
      <figcaption className="mt-1 flex items-center justify-end gap-1 text-xs text-ink-soft">
        <span dir="ltr">08:00</span> <CheckCheck size={15} className="text-teal" aria-hidden="true" />
      </figcaption>
    </figure>
  )
}

function Section({ id, title, intro, children, className = '' }: { id: string; title: string; intro?: string; children: ReactNode; className?: string }) {
  return (
    <section id={id} className={`scroll-mt-20 py-16 sm:py-24 ${className}`}>
      <div className="mx-auto max-w-6xl px-5 sm:px-8">
        <h2 className="max-w-2xl text-3xl font-bold tracking-tight sm:text-4xl">{title}</h2>
        {intro && <p className="mt-3 max-w-2xl text-lg text-ink-soft">{intro}</p>}
        <div className="mt-10">{children}</div>
      </div>
    </section>
  )
}

const DAY = [
  { time: '08:00', title: 'A reminder at the right minute', text: 'Several times a day, certain weekdays or every few days. Each medicine keeps its own schedule, in your timezone.' },
  { time: '08:05', title: 'One tap to confirm', text: 'Mark it taken, snooze ten minutes or skip. Unanswered doses are recorded as missed after 30 minutes.' },
  { time: '14:00', title: 'A pack that never surprises you', text: 'Healix counts the doses left and warns you before the pack runs out.' },
  { time: '21:00', title: 'A record your doctor can use', text: 'See what was taken and what was missed. Share it with a doctor or nurse, and stop sharing whenever you like.' },
]
const STEPS = [
  ['Add your medicines', 'Copy the name, dose and times from your prescription.'],
  ['Choose where reminders arrive', 'Confirm your WhatsApp number with a code, or use email.'],
  ['Confirm each dose', 'Your schedule, stock and history stay up to date by themselves.'],
]
const TRUST = [
  ['Your account is yours alone', 'Every record is tied to its owner in the database, and every request is checked again on the server.'],
  ['Nothing shared without a yes', 'WhatsApp messages, AI access to your health profile and doctor access each need your own permission, and each can be withdrawn.'],
  ['Passwords we cannot read', 'They are stored as Argon2 hashes. Changing yours signs out every other device.'],
  ['Leave whenever you want', 'Deleting your account deletes your medicines, history and conversations with it.'],
]

export default function Landing() {
  const { t } = useLanguage()
  const { user } = useAuth()
  const start = user ? homeFor(user.role) : '/register'
  const startLabel = t(user ? 'Open my dashboard' : 'Create a free account')
  const links = [['#day', 'Features'], ['#how', 'How it works'], ['#assistant', 'Assistant'], ['#trust', 'Privacy']]

  return (
    <div>
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-white focus:p-3">{t('Skip to content')}</a>
      <header className="sticky top-0 z-30 border-b border-line bg-paper/95 backdrop-blur-sm">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-5 sm:px-8">
          <Logo />
          <nav aria-label={t('Main')} className="hidden gap-7 text-sm font-semibold text-ink-soft md:flex">
            {links.map(([href, label]) => <a key={href} href={href} className="hover:text-ink">{t(label)}</a>)}
          </nav>
          <div className="flex items-center gap-1">
            <LanguageToggle />
            {user ? <Link to={start} className="btn-primary max-sm:hidden">{startLabel}</Link> : <Link to="/login" className="btn-secondary">{t('Sign in')}</Link>}
          </div>
        </div>
      </header>

      <main id="main">
        <section className="mx-auto grid max-w-6xl items-center gap-10 px-5 pb-20 pt-12 sm:px-8 sm:pt-16 lg:grid-cols-[1fr_1.15fr] lg:gap-14">
          <div>
            <h1 className="text-4xl font-bold leading-[1.1] tracking-tight sm:text-5xl rtl:leading-[1.35]">{t('Every medicine, at its time.')}</h1>
            <p className="mt-5 max-w-lg text-lg text-ink-soft">{t('Healix sends a WhatsApp message when a dose is due and explains each medicine in plain Arabic or English.')}</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to={start} className="btn-primary !px-6 !text-base">{startLabel}</Link>
              <a href="#how" className="btn-secondary !px-6 !text-base">{t('See how it works')}</a>
            </div>
          </div>
          <div className="relative pb-14 sm:pb-10">
            <img src="/morning-reminder.jpg" width="1270" height="712" className="aspect-[4/3] w-full rounded-2xl object-cover object-[48%_50%]"
              alt={t('An elderly man in his armchair looks at a clock that shows 08:00 and a medication reminder.')} />
            <WhatsAppMessage className="absolute bottom-0 end-4 w-[17.5rem] sm:end-8" />
          </div>
        </section>

        <Section id="day" title={t('A day with Healix')} className="border-y border-line bg-white">
          <ol className="grid gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-4">
            {DAY.map((d) => (
              <li key={d.time} className="border-t-2 border-sage-light pt-4">
                <time dir="ltr" className="block text-3xl font-bold tabular-nums text-sage-deep rtl:text-end">{d.time}</time>
                <h3 className="mt-3 text-lg font-bold">{t(d.title)}</h3>
                <p className="mt-1 text-ink-soft">{t(d.text)}</p>
              </li>
            ))}
          </ol>
        </Section>

        <Section id="how" title={t('Set up in three steps')}>
          <ol className="divide-y divide-line border-y border-line">
            {STEPS.map(([title, text], i) => (
              <li key={title} className="grid gap-1 py-6 sm:grid-cols-[4rem_1fr_1.4fr] sm:items-baseline sm:gap-6">
                <span className="text-2xl font-bold text-sage">{i + 1}</span>
                <h3 className="text-xl font-bold">{t(title)}</h3>
                <p className="text-ink-soft">{t(text)}</p>
              </li>
            ))}
          </ol>
        </Section>

        <section id="whatsapp" className="bg-sage-deep py-16 text-white sm:py-24">
          <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 sm:px-8 lg:grid-cols-2">
            <div>
              <h2 className="text-3xl font-bold tracking-tight sm:text-4xl">{t('Reminders in the app you already open')}</h2>
              <p className="mt-3 text-lg text-mist">{t('Healix uses the official WhatsApp Business Platform. Nothing to install, and messages come even when the website is closed.')}</p>
              <ul className="mt-6 space-y-3">
                {['Only after you confirm your number and agree', 'Reply STOP and the messages end', 'Every message is logged, with its delivery status'].map((x) => (
                  <li key={x} className="flex gap-3"><Check size={20} className="mt-0.5 shrink-0 text-sage-light" aria-hidden="true" />{t(x)}</li>
                ))}
              </ul>
              <p className="mt-6 text-sm text-mist">{t('Delivery depends on WhatsApp and your connection, so a message can sometimes be late.')}</p>
            </div>
            <div className="rounded-2xl bg-mist p-6 text-ink sm:p-10"><WhatsAppMessage className="max-w-xs" /></div>
          </div>
        </section>

        <section id="assistant" className="scroll-mt-20 py-16 sm:py-24">
          <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 sm:px-8 lg:grid-cols-[1.1fr_1fr]">
            <figure className="space-y-3 rounded-2xl border border-line bg-white p-5 sm:p-8">
              <p className="ms-auto w-fit max-w-[85%] rounded-2xl rounded-ee-sm bg-sage-deep px-4 py-2.5 text-white">{t('I forgot my morning dose. Should I take two tonight?')}</p>
              <p className="w-fit max-w-[90%] rounded-2xl rounded-es-sm bg-paper px-4 py-3">{t('Please do not take a double dose. What to do depends on the medicine and how soon the next dose is. Check the leaflet, or ask your pharmacist.')}</p>
              <figcaption className="pt-2 text-sm text-ink-soft">{t('Example conversation')}</figcaption>
            </figure>
            <div>
              <h2 className="text-3xl font-bold tracking-tight sm:text-4xl">{t('Ask what a medicine is for')}</h2>
              <p className="mt-3 text-lg text-ink-soft">{t('The assistant knows the medicines you added. It explains uses, food, side effects and possible interactions in simple words.')}</p>
              <p className="mt-4 text-lg text-ink-soft">{t('It never sets a dose, never diagnoses and never tells you to stop a treatment. For those, it sends you to your doctor or pharmacist.')}</p>
            </div>
          </div>
        </section>

        <Section id="trust" title={t('Health information deserves care')} className="border-t border-line bg-white">
          <dl className="grid gap-x-12 gap-y-8 sm:grid-cols-2">
            {TRUST.map(([title, text]) => <div key={title}><dt className="text-lg font-bold">{t(title)}</dt><dd className="mt-1 text-ink-soft">{t(text)}</dd></div>)}
          </dl>
        </Section>

        <section className="bg-mist py-16">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-6 px-5 sm:px-8">
            <h2 className="text-2xl font-bold sm:text-3xl">{t('Start with your next dose.')}</h2>
            <Link to={start} className="btn-primary !px-6 !text-base">{startLabel}</Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-line py-10">
        <div className="mx-auto max-w-6xl px-5 sm:px-8">
          <div className="flex flex-wrap items-center justify-between gap-6">
            <Logo />
            <nav aria-label={t('Footer')} className="flex flex-wrap gap-x-6 gap-y-2 text-sm font-semibold text-ink-soft">
              {links.map(([href, label]) => <a key={href} href={href} className="hover:text-ink">{t(label)}</a>)}
              <Link to="/privacy" className="hover:text-ink">{t('Privacy policy')}</Link>
              <Link to="/login" className="hover:text-ink">{t('Sign in')}</Link>
            </nav>
          </div>
          <p className="mt-6 max-w-3xl text-sm text-ink-soft">{t('Healix gives reminders and general information. It is not a medical device and does not replace a doctor or pharmacist. In an emergency, call your local emergency number.')}</p>
        </div>
      </footer>
    </div>
  )
}
