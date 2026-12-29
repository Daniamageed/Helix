import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import ReminderPrompt from '../components/ReminderPrompt'
import { DoseTag, ErrorNote, Loading, PageShell, errorText } from '../components/ui'
import { useLanguage } from '../i18n'
import { useDay, useTime } from '../lib/time'
import type { Counts, Dose, Medicine } from '../types'

interface Data { today: Dose[]; upcoming: Dose[]; meds: Medicine[]; week: Counts }

const HOUR = 3_600_000

export default function PatientOverview() {
  const { t } = useLanguage()
  const time = useTime()
  const day = useDay()
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<number | null>(null)

  const load = useCallback(async () => {
    try {
      const [today, upcoming, meds, adherence] = await Promise.all([api.today(), api.upcoming(), api.medicines(), api.adherence(7)])
      setData({ today, upcoming, meds, week: adherence.summary })
      setError('')
    } catch (e) {
      setError(errorText(e))
    }
  }, [])

  useEffect(() => {
    const refresh = () => void load()
    refresh()
    const timer = setInterval(refresh, 30000)
    window.addEventListener('healix:doses', refresh)
    return () => {
      clearInterval(timer)
      window.removeEventListener('healix:doses', refresh)
    }
  }, [load])

  async function mark(id: number, status: 'taken' | 'skipped') {
    setBusy(id)
    try {
      await api.setDose(id, status)
      await load()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(null)
    }
  }

  const now = new Date()
  if (!data) return <PageShell title={t('Today')}><ErrorNote message={error} />{!error && <Loading />}</PageShell>

  if (data.meds.length === 0) {
    return (
      <PageShell title={t('Today')} intro={day(now)}>
        <ErrorNote message={error} />
        <div className="panel">
          <h2 className="text-lg font-bold">{t('Add your first medicine')}</h2>
          <p className="mb-5 mt-1 text-ink-soft">{t('Enter the name, dose and times from your prescription. Reminders start straight away.')}</p>
          <div className="flex flex-wrap gap-3">
            <Link to="/patient/medicines" className="btn-primary">{t('Add a medicine')}</Link>
            <Link to="/patient/profile" className="btn-secondary">{t('Fill in health profile')}</Link>
          </div>
        </div>
        <div className="mt-4"><ReminderPrompt /></div>
      </PageShell>
    )
  }

  const next = data.upcoming[0]
  const taken = data.today.filter((d) => d.status === 'taken').length
  const low = data.meds.filter((m) => m.quantity <= m.low_threshold)
  const later = data.upcoming.filter((d) => !data.today.some((x) => x.id === d.id))
  const groups = new Map<string, Dose[]>()
  for (const d of later) groups.set(day(d.due_at), [...(groups.get(day(d.due_at)) ?? []), d])

  return (
    <PageShell title={t('Today')} intro={day(now)}>
      <ErrorNote message={error} />
      <ReminderPrompt />
      <section className="grid gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-[1.6fr_1fr_1fr]">
        <div className="bg-sage-deep p-5 text-white sm:p-6">
          <h2 className="text-sm text-mist">{t('Next dose')}</h2>
          {next ? (
            <>
              <p className="mt-1 text-2xl font-bold" dir="auto">{next.name}</p>
              <p className="text-mist"><bdi>{next.dose}</bdi> · {day(next.due_at) === day(now) ? '' : `${day(next.due_at)}, `}{time(next.due_at)}</p>
            </>
          ) : <p className="mt-1 text-lg">{t('Nothing scheduled in the next 7 days.')}</p>}
        </div>
        <div className="bg-white p-5 sm:p-6">
          <h2 className="text-sm text-ink-soft">{t('Taken today')}</h2>
          <p className="mt-1 text-2xl font-bold tabular-nums">{t('{taken} of {total}', { taken, total: data.today.length })}</p>
        </div>
        <div className="bg-white p-5 sm:p-6">
          <h2 className="text-sm text-ink-soft">{t('Last 7 days')}</h2>
          <p className="mt-1 text-2xl font-bold tabular-nums">{data.week.rate === null ? '—' : `${data.week.rate}%`}</p>
          <p className="text-sm text-ink-soft">{t(data.week.rate === null ? 'Not enough doses yet' : 'of doses taken')}</p>
        </div>
      </section>

      {low.length > 0 && (
        <p className="mt-4 rounded-xl bg-amber-soft px-4 py-3 text-sm text-amber">
          <strong>{t('Running low')}: </strong>
          {low.map((m) => t('{name} ({count} left)', { name: m.name, count: m.quantity })).join(', ')}.{' '}
          <Link to="/patient/medicines" className="font-semibold underline underline-offset-2">{t('Update quantities')}</Link>
        </p>
      )}

      <section className="mt-8">
        <h2 className="mb-3 text-lg font-bold">{t("Today's schedule")}</h2>
        {data.today.length === 0 ? <p className="text-ink-soft">{t('No doses today.')}</p> : (
          <ol className="divide-y divide-line rounded-xl border border-line bg-white">
            {data.today.map((d) => {
              const wait = new Date(d.due_at).getTime() - now.getTime()
              const upcoming = d.status === 'pending' && wait > 0
              return (
                <li key={d.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 sm:px-5">
                  <time className="w-20 font-bold tabular-nums" dateTime={d.due_at}>{time(d.due_at)}</time>
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold" dir="auto">{d.name}</p>
                    <p className="text-sm text-ink-soft" dir="auto">{d.dose}</p>
                  </div>
                  <DoseTag status={upcoming ? 'upcoming' : d.status} />
                  {d.status !== 'taken' && wait < HOUR && (
                    <div className="flex gap-1 max-sm:w-full">
                      <button className="btn-secondary max-sm:flex-1" disabled={busy === d.id} onClick={() => void mark(d.id, 'taken')}>{t('Mark taken')}</button>
                      {d.status === 'pending' && (
                        <button className="btn-quiet" disabled={busy === d.id} onClick={() => void mark(d.id, 'skipped')}>{t('Skip')}</button>
                      )}
                    </div>
                  )}
                </li>
              )
            })}
          </ol>
        )}
      </section>

      {groups.size > 0 && (
        <section className="mt-8">
          <h2 className="mb-3 text-lg font-bold">{t('Coming up')}</h2>
          <div className="space-y-2">
            {[...groups].map(([label, doses], i) => (
              <details key={label} open={i === 0} className="rounded-xl border border-line bg-white px-4 py-3 sm:px-5">
                <summary className="cursor-pointer font-semibold">{label} <span className="font-normal text-ink-soft">({doses.length})</span></summary>
                <ul className="mt-2 space-y-1.5 text-sm">
                  {doses.map((d) => (
                    <li key={d.id} className="flex gap-4"><span className="w-20 tabular-nums">{time(d.due_at)}</span><span dir="auto">{d.name}, {d.dose}</span></li>
                  ))}
                </ul>
              </details>
            ))}
          </div>
        </section>
      )}
    </PageShell>
  )
}
