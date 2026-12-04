import type { ReactNode } from 'react'

// أنماط مشتركة للوحات التحكم (ألوان navy من الـ palette)
export const inputClass =
  'w-full rounded-lg bg-navy-900 border border-navy-700 px-3 py-2.5 text-sm text-navy-100 placeholder:text-navy-400/70 focus:outline-none focus:border-navy-400'

export const primaryBtn =
  'bg-navy-100 text-navy-900 text-sm font-medium px-5 py-2.5 rounded-full hover:bg-white transition-colors disabled:opacity-50 disabled:cursor-not-allowed'

export const secondaryBtn =
  'border border-navy-600 text-navy-100 text-sm font-medium px-5 py-2.5 rounded-full hover:bg-navy-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed'

export const cardClass =
  'rounded-2xl p-5 sm:p-6 bg-navy-800 border border-navy-700/60 shadow-[0_10px_30px_-12px_rgba(0,0,0,0.6)]'

export const tableWrapClass =
  'overflow-x-auto rounded-2xl bg-navy-800 border border-navy-700/60 shadow-[0_10px_30px_-12px_rgba(0,0,0,0.6)]'

export function Field({
  label,
  hint,
  children,
}: {
  label: string
  hint?: string
  children: ReactNode
}) {
  return (
    <label className="block">
      <span className="block text-sm text-navy-100 mb-1.5">{label}</span>
      {children}
      {hint && <span className="block text-xs text-navy-400 mt-1">{hint}</span>}
    </label>
  )
}

export function ErrorNote({ message }: { message: string }) {
  if (!message) return null
  return (
    <p role="alert" className="text-sm text-red-200 bg-red-500/15 rounded-lg px-3 py-2">
      {message}
    </p>
  )
}

export const errorText = (e: unknown): string =>
  e instanceof Error ? e.message : 'Something went wrong'
