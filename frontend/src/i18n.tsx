import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { arabic } from './ar'

export type Language = 'en' | 'ar'
type Values = Record<string, string | number>

interface LanguageContextValue {
  language: Language
  setLanguage: (language: Language) => void
  t: (text: string, values?: Values) => string
}

const LanguageContext = createContext<LanguageContextValue | null>(null)

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguage] = useState<Language>(() => {
    const saved = window.localStorage.getItem('healix-language') ?? navigator.language
    return saved.startsWith('ar') ? 'ar' : 'en'
  })

  useEffect(() => {
    document.documentElement.lang = language
    document.documentElement.dir = language === 'ar' ? 'rtl' : 'ltr'
    document.title = language === 'ar' ? 'Healix | كل دواء في موعده' : 'Healix | Every medicine, at its time'
    window.localStorage.setItem('healix-language', language)
  }, [language])

  const t = useCallback(
    (text: string, values?: Values) => {
      let result = language === 'ar' ? arabic[text] ?? text : text
      for (const [key, value] of Object.entries(values ?? {})) {
        result = result.split(`{${key}}`).join(String(value))
      }
      return result
    },
    [language],
  )

  const value = useMemo(() => ({ language, setLanguage, t }), [language, t])
  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>
}

export function useLanguage() {
  const context = useContext(LanguageContext)
  if (!context) throw new Error('useLanguage must be used inside LanguageProvider')
  return context
}
