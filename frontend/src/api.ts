import type {
  Adherence, Alert, CareLink, ChatReply, ChatTurn, ClinicPatient, Conversation, Device, Dose, HealthProfile, Medicine,
  MedicineInput, NotificationLogRow, NotificationSettings, Page, User,
} from './types'

// The access token lives in memory only, out of reach of anything that reads browser storage.
// The refresh token is an HttpOnly cookie this code cannot see.
let accessToken: string | null = null
let onSignedOut: () => void = () => {}
let refreshing: Promise<User | null> | null = null

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

export interface Session {
  access_token: string
  user: User
}

export const setSignedOutHandler = (handler: () => void) => {
  onSignedOut = handler
}

function send(method: string, path: string, body?: unknown): Promise<Response> {
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`
  return fetch(`/api${path}`, {
    method,
    headers,
    credentials: 'same-origin',
    body: body === undefined ? undefined : JSON.stringify(body),
  }).catch(() => {
    throw new ApiError('Cannot reach the server. Check your connection and try again.', 0)
  })
}

async function read<T>(res: Response): Promise<T> {
  const data: unknown = await res.json().catch(() => null)
  if (res.ok) return data as T
  const detail = (data as { detail?: unknown } | null)?.detail
  let message = 'Something went wrong'
  if (typeof detail === 'string') message = detail
  else if (Array.isArray(detail) && detail[0]?.msg) message = String(detail[0].msg)
  else if (res.status >= 500) message = 'Cannot reach the server. Check your connection and try again.'
  throw new ApiError(message, res.status)
}

/** Restores the session from the cookie. Shared, so parallel requests refresh once. */
export function restoreSession(): Promise<User | null> {
  refreshing ??= (async () => {
    for (let attempt = 0; attempt < 3; attempt++) {
      const res = await send('POST', '/auth/refresh')
      if (!res.ok) await res.clone().text() // an unread body keeps the connection open
      if (res.status === 409) {
        // Another tab has just refreshed; the browser holds its new cookie already.
        await new Promise((done) => setTimeout(done, 300 * (attempt + 1)))
        continue
      }
      if (res.status === 401 || res.status === 403) break
      const session = await read<Session>(res)
      accessToken = session.access_token
      return session.user
    }
    accessToken = null
    return null
  })().finally(() => {
    refreshing = null
  })
  return refreshing
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const used = accessToken
  let res = await send(method, path, body)
  if (res.status === 401 && used) {
    await res.clone().text()
    if (accessToken !== used || (await restoreSession())) res = await send(method, path, body)
    if (res.status === 401) onSignedOut()
  }
  return read<T>(res)
}

const get = <T>(path: string) => request<T>('GET', path)
const post = <T>(path: string, body?: unknown) => request<T>('POST', path, body)

const start = (session: Session): User => {
  accessToken = session.access_token
  return session.user
}

export const api = {
  register: (body: { email: string; password: string; full_name: string; role: string; language: string; timezone: string }) =>
    post<{ ok: boolean }>('/auth/register', body),
  login: async (email: string, password: string) =>
    start(await read<Session>(await send('POST', '/auth/login', { email, password }))),
  logout: async () => {
    await send('POST', '/auth/logout').catch(() => null)
    accessToken = null
  },
  verifyEmail: (token: string) => post<{ ok: boolean }>('/auth/verify-email', { token }),
  resendVerification: () => post<{ ok: boolean }>('/auth/resend-verification'),
  forgotPassword: (email: string) => post<{ ok: boolean }>('/auth/forgot-password', { email }),
  resetPassword: (token: string, password: string) => post<{ ok: boolean }>('/auth/reset-password', { token, password }),
  me: () => get<User>('/auth/me'),
  updateAccount: (body: Partial<Pick<User, 'full_name' | 'timezone' | 'language'>>) => request<User>('PATCH', '/auth/me', body),
  changePassword: async (current_password: string, new_password: string) =>
    start(await post<Session>('/auth/change-password', { current_password, new_password })),
  deleteAccount: (password: string) => post<{ deleted: boolean }>('/auth/delete-account', { password }),

  profile: () => get<HealthProfile>('/patient'),
  saveProfile: (p: HealthProfile) => request<HealthProfile>('PUT', '/patient', p),

  medicines: () => get<Medicine[]>('/medicines'),
  addMedicine: (m: MedicineInput) => post<Medicine>('/medicines', m),
  editMedicine: (id: number, m: MedicineInput) => request<Medicine>('PUT', `/medicines/${id}`, m),
  deleteMedicine: (id: number) => request<{ deleted: boolean }>('DELETE', `/medicines/${id}`),
  recheckMedicine: (id: number) => post<Medicine>(`/medicines/${id}/review`),
  takeMedicine: (id: number) => post<{ remaining: number }>(`/medicines/${id}/take`),
  setQuantity: (id: number, quantity: number) => request<Medicine>('PUT', `/medicines/${id}/quantity`, { quantity }),
  searchDrugs: (q: string) => get<{ id: number; name: string }[]>(`/drugs/search?q=${encodeURIComponent(q)}`),

  today: () => get<Dose[]>('/doses/today'),
  upcoming: () => get<Dose[]>('/doses/upcoming?days=7&limit=200'),
  setDose: (id: number, status: 'taken' | 'missed' | 'skipped') =>
    post<{ dose: Dose; remaining: number }>(`/doses/${id}/status`, { status }),
  history: (status: string, before?: number | null) =>
    get<Page<Dose>>(`/history?limit=50${status ? `&status=${status}` : ''}${before ? `&before=${before}` : ''}`),
  adherence: (days: number) => get<Adherence>(`/adherence?days=${days}`),

  alerts: () => get<Alert[]>('/alerts'),
  alertTaken: (id: string) => post(`/alerts/${id}/taken`),
  alertSnooze: (id: string) => post(`/alerts/${id}/snooze`, { minutes: 10 }),
  alertDismiss: (id: string) => post(`/alerts/${id}/dismiss`),

  chat: (message: string, conversation_id: number | null, medicine_id: number | null) =>
    post<ChatReply>('/chat', { message, conversation_id, medicine_id }),
  conversations: () => get<Conversation[]>('/conversations'),
  conversation: (id: number) => get<{ id: number; messages: ChatTurn[] }>(`/conversations/${id}`),
  deleteConversation: (id: number) => request<{ deleted: boolean }>('DELETE', `/conversations/${id}`),

  notificationSettings: () => get<NotificationSettings>('/notifications/settings'),
  updateNotifications: (body: Partial<Pick<NotificationSettings, 'whatsapp_enabled' | 'email_enabled' | 'followup_minutes'>>) =>
    request<NotificationSettings>('PATCH', '/notifications/settings', body),
  startWhatsApp: (phone: string) => post<{ number: string }>('/notifications/whatsapp/start', { phone, consent: true }),
  verifyWhatsApp: (code: string) => post<NotificationSettings>('/notifications/whatsapp/verify', { code }),
  removeWhatsApp: () => request<NotificationSettings>('DELETE', '/notifications/whatsapp'),
  pushKey: () => get<{ key: string }>('/push'),
  pushSubscribe: (body: PushSubscriptionJSON) => post<{ ok: boolean }>('/push/subscribe', body),
  pushUnsubscribe: (endpoint: string) => post<{ ok: boolean }>('/push/unsubscribe', { endpoint }),
  testMessage: () => post<{ push: boolean; email: boolean }>('/notifications/test'),
  notificationLog: () => get<Page<NotificationLogRow>>('/notifications/log?limit=20'),

  devices: () => get<Device[]>('/devices'),
  addDevice: (name: string) => post<{ key: string; devices: Device[] }>('/devices', { name }),
  removeDevice: (id: number) => request<Device[]>('DELETE', `/devices/${id}`),

  careLinks: () => get<CareLink[]>('/care-links'),
  addCareLink: (email: string) => post<CareLink[]>('/care-links', { email }),
  removeCareLink: (id: number) => request<CareLink[]>('DELETE', `/care-links/${id}`),
  clinicPatients: () => get<{ id: number; name: string }[]>('/clinic/patients?limit=200'),
  clinicPatient: (id: number, days: number) => get<ClinicPatient>(`/clinic/patients/${id}?days=${days}`),
  clinicDoses: (id: number, days: number, before?: number | null) =>
    get<Page<Dose>>(`/clinic/patients/${id}/doses?days=${days}${before ? `&before=${before}` : ''}`),
}
