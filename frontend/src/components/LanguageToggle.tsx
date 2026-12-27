import { api } from '../api'
import { useAuth } from '../auth'
import { useLanguage } from '../i18n'

export default function LanguageToggle() {
  const { language, setLanguage } = useLanguage()
  const { user, setUser } = useAuth()
  const next = language === 'en' ? 'ar' : 'en'
  function change() {
    setLanguage(next)
    // Reminders and AI reviews are written in the account's language.
    if (user) void api.updateAccount({ language: next }).then(setUser).catch(() => undefined)
  }
  return (
    <button type="button" className="btn-quiet" lang={next} onClick={change}>
      {next === 'ar' ? 'العربية' : 'English'}
    </button>
  )
}
