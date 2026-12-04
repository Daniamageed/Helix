import type {
  Adherence,
  Alert,
  ChatMessage,
  ChatReply,
  HistoryRow,
  Medicine,
  NewMedicine,
  Patient,
} from './types'

// كل الطلبات تروح لـ /api (Vite يحولها للـ backend على المنفذ 8000)
async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    })
  } catch {
    throw new Error('Cannot reach the server. Start the backend: uvicorn api:app --port 8000')
  }

  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') detail = body.detail
      else if (Array.isArray(body.detail)) {
        detail = body.detail.map((d: { msg: string }) => d.msg).join(', ')
      }
    } catch {
      /* الرد ما كان JSON */
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
})

export const httpApi = {
  getPatient: () => request<Patient>('/patient'),
  savePatient: (p: Patient) => request<Patient>('/patient', json('PUT', p)),

  medicines: () => request<Medicine[]>('/medicines'),
  addMedicine: (m: NewMedicine) => request<Medicine>('/medicines', json('POST', m)),
  deleteMedicine: (id: number) => request<{ deleted: boolean }>(`/medicines/${id}`, json('DELETE')),
  recheckMedicine: (id: number) => request<Medicine>(`/medicines/${id}/review`, json('POST')),
  takeMedicine: (id: number) => request<{ remaining: number }>(`/medicines/${id}/take`, json('POST')),
  setQuantity: (id: number, quantity: number) =>
    request<Medicine>(`/medicines/${id}/quantity`, json('PUT', { quantity })),

  chat: (message: string, history: ChatMessage[], medicineId?: number) =>
    request<ChatReply>('/chat', json('POST', { message, history, medicine_id: medicineId ?? null })),

  history: () => request<HistoryRow[]>('/history?limit=200'),
  adherence: (days = 7) => request<Adherence>(`/adherence?days=${days}`),

  searchDrugs: (q: string) =>
    request<{ id: number; name: string }[]>(`/drugs/search?q=${encodeURIComponent(q)}`),
  drugsCount: () => request<{ count: number }>('/drugs/count'),
  syncCatalog: () => request<{ count: number }>('/catalog/sync', json('POST')),

  alerts: () => request<Alert[]>('/alerts'),
  alertTaken: (id: number) => request<{ ok: boolean }>(`/alerts/${id}/taken`, json('POST')),
  alertSnooze: (id: number, minutes = 10) =>
    request<{ ok: boolean }>(`/alerts/${id}/snooze`, json('POST', { minutes })),
  alertDismiss: (id: number) => request<{ ok: boolean }>(`/alerts/${id}/dismiss`, json('POST')),
}

export type Api = typeof httpApi
