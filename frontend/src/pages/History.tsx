import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import DoseTable from '../components/DoseTable'
import { ErrorNote, Loading, PageShell, errorText } from '../components/ui'
import { useLanguage } from '../i18n'
import type { Dose, Page } from '../types'

const FILTERS = [['', 'All'], ['taken', 'Taken'], ['missed', 'Missed'], ['skipped', 'Skipped']]

export default function History() {
  const { t } = useLanguage()
  const [filter, setFilter] = useState('')
  const [page, setPage] = useState<Page<Dose> | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => api.history(filter).then(setPage).catch((e: unknown) => setError(errorText(e))), [filter])
  useEffect(() => void load(), [load])

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    await action().catch((e: unknown) => setError(errorText(e)))
    setBusy(false)
  }
  const more = () => run(async () => {
    const next = await api.history(filter, page?.next)
    setPage((p) => ({ items: [...(p?.items ?? []), ...next.items], next: next.next }))
  })
  const correct = (d: Dose) => run(async () => {
    await api.setDose(d.id, d.status === 'taken' ? 'missed' : 'taken')
    await load()
  })

  return (
    <PageShell title={t('Dose history')} intro={t('Every dose you took, missed or skipped. You can correct a mistake here.')}>
      <div className="mb-4 flex flex-wrap gap-1" role="group" aria-label={t('Show')}>
        {FILTERS.map(([value, label]) => (
          <button key={value} aria-pressed={filter === value} onClick={() => setFilter(value)} className="btn-quiet aria-pressed:bg-mist aria-pressed:text-sage-deep">{t(label)}</button>
        ))}
      </div>
      <ErrorNote message={error} />
      {!page ? !error && <Loading /> : page.items.length === 0 ? (
        <p className="panel text-ink-soft">{t('Nothing here yet. Doses appear once their time has passed.')}</p>
      ) : (
        <>
          <DoseTable rows={page.items} action={(d) => (
            <button className="btn-quiet" disabled={busy} onClick={() => void correct(d)}>{t(d.status === 'taken' ? 'Mark missed' : 'Mark taken')}</button>
          )} />
          {page.next && <button className="btn-secondary mt-4" disabled={busy} onClick={() => void more()}>{t('Show more')}</button>}
        </>
      )}
    </PageShell>
  )
}
