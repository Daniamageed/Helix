import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { errorText } from '../components/ui'
import type { Adherence } from '../types'

// يجيب بيانات الالتزام ويحدّثها كل 15 ثانية.
export function useAdherence(days: number) {
  const [data, setData] = useState<Adherence | null>(null)
  const [error, setError] = useState('')

  const reload = useCallback(() => {
    return api
      .adherence(days)
      .then((d) => {
        setData(d)
        setError('')
      })
      .catch((e: unknown) => setError(errorText(e)))
  }, [days])

  useEffect(() => {
    void reload()
    const timer = setInterval(() => void reload(), 15000)
    return () => clearInterval(timer)
  }, [reload])

  return { data, error, reload }
}
