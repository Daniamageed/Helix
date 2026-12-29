import { useEffect } from 'react'
import LanguageToggle from '../components/LanguageToggle'
import Logo from '../components/Logo'
import { useLanguage } from '../i18n'

// Describes what the code really does. Change it together with models.py, worker.py (cleanup), chat_service.py
// (what Gemini receives) or a new outside service.
const SECTIONS: [string, string[]][] = [
  ['What we store', [
    'Your account: name, email, language, timezone, and whether you are a patient or a clinician. Your password is stored only as a hash that we cannot read.',
    'Your medicines: name, dose, instructions, times and the number left, plus each dose you took, missed or skipped.',
    'Your health profile, if you fill it in: age, sex, weight, conditions, allergies and other medicines.',
    'Your conversations with the assistant, and the explanations it wrote about your medicines.',
    'Your reminder settings, a log of the reminders sent, the address your browser gives us if you turn on notifications, your WhatsApp number if you add one, and any home device you connect.',
    'Technical records that protect accounts: IP addresses used to limit repeated attempts, and the browser type of each sign-in.',
  ]],
  ['How we use it', [
    'To run your schedule, send the reminders you turn on, explain your medicines and keep your account safe.',
    'We do not sell your information, show ads or use advertising trackers.',
  ]],
  ['The AI assistant', [
    'When you add a medicine, its details are sent to Google Gemini to write an explanation. This happens even if you never open the assistant.',
    'When you ask a question, Gemini receives your message, the recent messages in that conversation and your list of medicines with their doses and times.',
    'Your health profile is sent only if you agree on the Health profile page. You can withdraw that at any time.',
    'Healix does not add your name or email to these requests. Please do not write names, addresses or ID numbers in your messages.',
    'Google handles this data under its own terms. On free plans it may use it to improve its products, and people may review it.',
  ]],
  ['Who else receives information', [
    'Vercel and Railway host the website, the server and the database.',
    'Our email service receives your address and the content of the message. Email reminders include the name and dose of the medicine.',
    'If you turn on notifications, the maker of your browser (Google, Apple, Mozilla or Microsoft) delivers them. The text is encrypted on the way, so it cannot read the name of the medicine, but the name shows on your screen.',
    'If you turn on WhatsApp, Meta receives your number, the name of the medicine and the time of the dose. So does ElevenLabs, when the site sends through it.',
    'openFDA, a US government database, receives the name of a medicine when we look up its label. It is not told who asked.',
    'These companies may process information outside your country.',
  ]],
  ['Sharing with a doctor or nurse', [
    'Nobody sees your record unless you add their email. They can then read your name, health profile, adherence and dose history, but cannot change anything.',
    'Healix does not check professional licences. Only add someone you know, and check the address carefully.',
    'You can remove access at any time, and it stops immediately.',
  ]],
  ['How long we keep it', [
    'Your medicines, history and conversations stay until you delete them or your account. Deleting a medicine also deletes its history.',
    'Deleting your account removes your health information from our database. You can do it yourself on the Account page.',
    'Some records are removed on a schedule: records of account emails after about 30 days, sign-in sessions after about 14 days and IP limits after about 2 days. This can be after you delete your account.',
    "Messages already sent, and copies held by the companies above, follow those companies' own rules.",
  ]],
  ['Cookies', [
    'One cookie keeps you signed in. Your browser also remembers your language and whether notifications are on. There are no other cookies.',
  ]],
  ['Security', [
    'Connections are encrypted and every request is checked against its owner. No website can promise perfect security, so choose a password you use nowhere else.',
  ]],
]

export default function Privacy() {
  const { t } = useLanguage()
  // The braces matter: newer browsers return a promise from scrollTo, and React would call it as a cleanup.
  useEffect(() => { window.scrollTo({ top: 0, behavior: 'instant' }) }, [])
  return (
    <div>
      <header className="mx-auto flex w-full max-w-3xl items-center justify-between px-5 py-4 sm:px-8">
        <Logo />
        <LanguageToggle />
      </header>
      <main className="mx-auto max-w-3xl px-5 pb-20 pt-8 sm:px-8">
        <h1 className="text-4xl font-bold tracking-tight rtl:leading-[1.35]">{t('Privacy policy')}</h1>
        <p className="mt-2 text-sm text-ink-soft">{t('Last updated: 29 December 2026')}</p>
        <p className="mt-6 text-lg">{t('Healix is a personal project, not a company or a medical service. This page explains what it stores, why, and who else receives it.')}</p>
        {SECTIONS.map(([title, points]) => (
          <section key={title} className="mt-10">
            <h2 className="text-2xl font-bold">{t(title)}</h2>
            <ul className="mt-3 list-disc space-y-2 ps-5 text-ink-soft">
              {points.map((point) => <li key={point}>{t(point)}</li>)}
            </ul>
          </section>
        ))}
        <section className="mt-10">
          <h2 className="text-2xl font-bold">{t('Questions')}</h2>
          <p className="mt-3 text-ink-soft">{t('Write to us on the project page. It is public, so do not include health information.')}</p>
          <a className="btn-secondary mt-4" href="https://github.com/Daniamageed/Helix/issues">{t('Open the project page')}</a>
        </section>
      </main>
    </div>
  )
}
