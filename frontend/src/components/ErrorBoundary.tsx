import { Component } from 'react'
import type { ReactNode } from 'react'
import { useLanguage } from '../i18n'
import Logo from './Logo'

function Broken() {
  const { t } = useLanguage()
  return (
    <div className="mx-auto max-w-3xl px-5 py-8" role="alert">
      <Logo />
      <h1 className="mb-2 mt-24 text-3xl font-bold">{t('Something went wrong')}</h1>
      <p className="mb-8 text-ink-soft">{t('Your saved data is not affected. Reload the page to continue.')}</p>
      <button className="btn-primary" onClick={() => window.location.reload()}>{t('Reload')}</button>
    </div>
  )
}

/** Without this, an error in one page would leave a blank screen. */
export default class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    return this.state.failed ? <Broken /> : this.props.children
  }
}
