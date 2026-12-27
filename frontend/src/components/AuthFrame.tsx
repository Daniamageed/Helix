import type { ReactNode } from 'react'
import { useLanguage } from '../i18n'
import LanguageToggle from './LanguageToggle'
import Logo from './Logo'

export function AuthFrame({ title, intro, children }: { title: string; intro?: string; children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-5 py-4 sm:px-8">
        <Logo />
        <LanguageToggle />
      </header>
      <main className="flex flex-1 items-start justify-center px-4 py-8 sm:items-center">
        <section className="w-full max-w-md rounded-2xl border border-line bg-white p-6 sm:p-8">
          <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
          {intro && <p className="mt-1 text-ink-soft">{intro}</p>}
          <div className="mt-6">{children}</div>
        </section>
      </main>
    </div>
  )
}

/** Development only: emails are saved on this computer, and the dev server shows them (see vite.config.ts). */
export function TestInbox() {
  const { t } = useLanguage()
  if (!import.meta.env.VITE_TEST_INBOX) return null
  return (
    <div className="mb-5 rounded-lg bg-amber-soft px-4 py-3 text-sm">
      <p className="mb-2">{t('Test mode: no real email is sent. Your link is in the test inbox.')}</p>
      <a className="btn-secondary" href="/test-inbox">{t('Open test inbox')}</a>
    </div>
  )
}
