import type { ReactNode } from 'react'

// عنوان الصفحة داخل لوحة التحكم.
export default function PageShell({
  title,
  intro,
  children,
}: {
  title: string
  intro?: string
  children: ReactNode
}) {
  return (
    <div className="text-white">
      <h1 className="text-3xl sm:text-4xl font-medium tracking-tight mb-2">{title}</h1>
      {intro && <p className="text-navy-400 text-sm leading-relaxed max-w-xl mb-8">{intro}</p>}
      {children}
    </div>
  )
}
