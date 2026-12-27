import { useAuth } from '../auth'
import { useLanguage } from '../i18n'

const locale = (language: string) => (language === 'ar' ? 'ar-IQ-u-nu-latn' : 'en-US')

function useFormat(options: Intl.DateTimeFormatOptions, zone?: string) {
  const { language } = useLanguage()
  const { user } = useAuth()
  const format = new Intl.DateTimeFormat(locale(language), { ...options, timeZone: zone ?? user?.timezone })
  return (iso: string | Date) => format.format(new Date(iso))
}

// Always in the account's timezone (or the patient's), never the device's.
export const useTime = (zone?: string) => useFormat({ hour: 'numeric', minute: '2-digit' }, zone)
export const useDay = (zone?: string) => useFormat({ weekday: 'long', day: 'numeric', month: 'long' }, zone)
export const useWhen = (zone?: string) => useFormat({ day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }, zone)

export function useClock() {
  const { language } = useLanguage()
  const format = new Intl.DateTimeFormat(locale(language), { hour: 'numeric', minute: '2-digit', timeZone: 'UTC' })
  return (hhmm: string) => format.format(new Date(`2000-01-01T${hhmm}:00Z`))
}

export const deviceZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Baghdad'
