// localApi.ts - نفس واجهة httpApi لكن بدون سيرفر: كل شي ينخزن بـ localStorage.
// الفحص بالـ AI غير متوفر هنا (يحتاج الـ backend)، فالتقييم يبقى null.
import type { Api } from './httpApi'
import type { Adherence, AdherenceEvent, Alert, HistoryRow, Medicine, Patient } from './types'

const K = {
  patient: 'mr.patient',
  meds: 'mr.medicines',
  history: 'mr.history',
  alerts: 'mr.alerts',
  fired: 'mr.fired',
  snoozed: 'mr.snoozed',
  nextId: 'mr.nextId',
  events: 'mr.events',
}

const GRACE_MS = 30 * 60_000 // بعدها الجرعة اللي ما انأخذت تنحسب فائتة (مثل الـ backend)

type StoredHistory = HistoryRow & { medicine_id: number }
type StoredEvent = AdherenceEvent & { medicine_id: number }
interface Snooze {
  due: number
  medicine_id: number
}

function read<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : fallback
  } catch {
    return fallback
  }
}

function write(key: string, value: unknown): void {
  localStorage.setItem(key, JSON.stringify(value))
}

function nextId(): number {
  const n = read<number>(K.nextId, 1)
  write(K.nextId, n + 1)
  return n
}

const pad = (n: number) => String(n).padStart(2, '0')
const dateKey = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
const localIso = (d: Date) =>
  `${dateKey(d)}T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
const TIME_RE = /^([01]\d|2[0-3]):[0-5]\d$/

const emptyPatient: Patient = {
  age: null,
  sex: null,
  weight_kg: null,
  conditions: '',
  allergies: '',
  other_meds: '',
  ai_consent: false,
}

function doseAlert(m: Medicine): Alert {
  return {
    id: nextId(),
    kind: 'dose',
    title: `Time for ${m.name}`,
    text: `${m.name} (${m.dose})`,
    created_at: localIso(new Date()),
    medicine_id: m.id,
    name: m.name,
    dose: m.dose,
    benefits: '',
    warnings: [],
  }
}

// نفس منطق الـ scheduler بالـ backend: يفحص الأوقات، بدون تكرار، ويرجّع المؤجَّل.
function tick(): void {
  const now = new Date()
  const hhmm = `${pad(now.getHours())}:${pad(now.getMinutes())}`
  const today = dateKey(now)
  const meds = read<Medicine[]>(K.meds, [])
  const alerts = read<Alert[]>(K.alerts, [])
  const fired = read<string[]>(K.fired, []).filter((k) => k.split('|')[1] === today)
  const events = read<StoredEvent[]>(K.events, [])

  for (const e of events) {
    if (e.status === 'pending' && new Date(e.due_at).getTime() < now.getTime() - GRACE_MS) {
      e.status = 'missed'
    }
  }

  const addDose = (m: Medicine) => {
    if (!alerts.some((a) => a.kind === 'dose' && a.medicine_id === m.id)) alerts.push(doseAlert(m))
  }

  for (const m of meds) {
    if (!m.times.includes(hhmm)) continue
    const key = `${m.id}|${today}|${hhmm}`
    if (fired.includes(key)) continue
    fired.push(key)
    events.push({
      id: nextId(),
      medicine_id: m.id,
      name: m.name,
      dose: m.dose,
      due_at: `${today}T${hhmm}:00`,
      status: 'pending',
      responded_at: null,
    })
    addDose(m)
  }

  const stillSnoozed: Snooze[] = []
  for (const s of read<Snooze[]>(K.snoozed, [])) {
    if (s.due <= now.getTime()) {
      const m = meds.find((x) => x.id === s.medicine_id)
      if (m) addDose(m)
    } else {
      stillSnoozed.push(s)
    }
  }

  write(K.alerts, alerts)
  write(K.fired, fired)
  write(K.events, events)
  write(K.snoozed, stillSnoozed)
}

function removeAlert(alertId: number): Alert | undefined {
  const alerts = read<Alert[]>(K.alerts, [])
  const found = alerts.find((a) => a.id === alertId)
  if (found) write(K.alerts, alerts.filter((a) => a.id !== alertId))
  return found
}

function takeDose(medicineId: number): number {
  const meds = read<Medicine[]>(K.meds, [])
  const med = meds.find((m) => m.id === medicineId)
  if (!med) throw new Error('Medicine not found')

  const history = read<StoredHistory[]>(K.history, [])
  history.push({
    id: nextId(),
    medicine_id: med.id,
    name: med.name,
    dose: med.dose,
    taken_at: localIso(new Date()),
  })
  write(K.history, history)

  med.quantity = Math.max(med.quantity - 1, 0)
  write(K.meds, meds)

  // آخر جرعة مجدولة لهذا الدواء (خلال 6 ساعات) وما انأخذت: تصير taken
  const events = read<StoredEvent[]>(K.events, [])
  const open = events
    .filter(
      (e) =>
        e.medicine_id === med.id &&
        e.status !== 'taken' &&
        new Date(e.due_at).getTime() >= Date.now() - 6 * 3_600_000,
    )
    .sort((a, b) => b.due_at.localeCompare(a.due_at))[0]
  if (open) {
    open.status = 'taken'
    open.responded_at = localIso(new Date())
    write(K.events, events)
  }

  if (med.quantity <= med.low_threshold) {
    const alerts = read<Alert[]>(K.alerts, [])
    alerts.push({
      id: nextId(),
      kind: 'info',
      title: 'Running low',
      text: `${med.name}: ${med.quantity} doses left. Time to get a new pack.`,
      created_at: localIso(new Date()),
    })
    write(K.alerts, alerts)
  }
  return med.quantity
}

export const localApi: Api = {
  async getPatient() {
    return read<Patient>(K.patient, emptyPatient)
  },
  async savePatient(p) {
    write(K.patient, p)
    return p
  },

  async medicines() {
    return read<Medicine[]>(K.meds, [])
  },
  async addMedicine(m) {
    const name = m.name.trim()
    const dose = m.dose.trim()
    if (!name) throw new Error('Medicine name is required')
    if (!dose) throw new Error('Dose is required')
    if (m.times.length === 0) throw new Error('Add at least one time, like 08:00')
    const bad = m.times.find((t) => !TIME_RE.test(t))
    if (bad) throw new Error(`"${bad}" is not a valid time. Use 24-hour HH:MM, like 08:00`)
    if (m.quantity < 0) throw new Error('Quantity cannot be negative')

    const med: Medicine = {
      id: nextId(),
      name,
      dose,
      times: m.times,
      quantity: m.quantity,
      low_threshold: 5,
      drug_id: null,
      review: null,
    }
    write(K.meds, [...read<Medicine[]>(K.meds, []), med])
    return med
  },
  async deleteMedicine(id) {
    write(K.meds, read<Medicine[]>(K.meds, []).filter((m) => m.id !== id))
    write(K.history, read<StoredHistory[]>(K.history, []).filter((h) => h.medicine_id !== id))
    write(K.alerts, read<Alert[]>(K.alerts, []).filter((a) => a.medicine_id !== id))
    write(K.snoozed, read<Snooze[]>(K.snoozed, []).filter((s) => s.medicine_id !== id))
    write(K.events, read<StoredEvent[]>(K.events, []).filter((e) => e.medicine_id !== id))
    return { deleted: true }
  },
  async recheckMedicine(id) {
    const med = read<Medicine[]>(K.meds, []).find((m) => m.id === id)
    if (!med) throw new Error('Medicine not found')
    return med
  },
  async takeMedicine(id) {
    return { remaining: takeDose(id) }
  },
  async setQuantity(id, quantity) {
    if (quantity < 0) throw new Error('Quantity cannot be negative')
    const meds = read<Medicine[]>(K.meds, [])
    const med = meds.find((m) => m.id === id)
    if (!med) throw new Error('Medicine not found')
    med.quantity = quantity
    write(K.meds, meds)
    return med
  },

  async history() {
    return read<StoredHistory[]>(K.history, [])
      .slice()
      .reverse()
      .map(({ id, name, dose, taken_at }) => ({ id, name, dose, taken_at }))
  },

  async adherence(days = 7): Promise<Adherence> {
    tick() // يحدّث الجرعات اللي انتهت مهلتها
    const since = Date.now() - days * 86_400_000
    const events = read<StoredEvent[]>(K.events, [])
      .filter((e) => new Date(e.due_at).getTime() >= since)
      .sort((a, b) => b.due_at.localeCompare(a.due_at))

    const count = (rows: StoredEvent[], status: string) => rows.filter((r) => r.status === status).length
    const rate = (taken: number, missed: number) =>
      taken + missed > 0 ? Math.round((taken / (taken + missed)) * 100) : null

    const byName = new Map<string, StoredEvent[]>()
    for (const e of events) byName.set(e.name, [...(byName.get(e.name) ?? []), e])

    const taken = count(events, 'taken')
    const missed = count(events, 'missed')
    return {
      summary: { days, taken, missed, pending: count(events, 'pending'), rate: rate(taken, missed) },
      by_medicine: [...byName.entries()]
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([name, rows]) => ({
          name,
          taken: count(rows, 'taken'),
          missed: count(rows, 'missed'),
          pending: count(rows, 'pending'),
          rate: rate(count(rows, 'taken'), count(rows, 'missed')),
        })),
      events: events.slice(0, 50).map((e) => ({
        id: e.id,
        name: e.name,
        dose: e.dose,
        due_at: e.due_at,
        status: e.status,
        responded_at: e.responded_at,
      })),
    }
  },

  // أسماء الأدوية الجاهزة وتقييم الـ AI يجون من الـ backend
  async searchDrugs() {
    return []
  },
  async chat() {
    throw new Error('The assistant needs the backend')
  },

  async drugsCount() {
    return { count: 0 }
  },
  async syncCatalog() {
    throw new Error('The drug list needs the backend')
  },

  async alerts() {
    tick()
    return read<Alert[]>(K.alerts, [])
  },
  async alertTaken(id) {
    const alert = removeAlert(id)
    if (alert?.medicine_id !== undefined) takeDose(alert.medicine_id)
    return { ok: true }
  },
  async alertSnooze(id, minutes = 10) {
    const alert = removeAlert(id)
    if (alert?.medicine_id !== undefined) {
      const snoozed = read<Snooze[]>(K.snoozed, [])
      snoozed.push({ due: Date.now() + minutes * 60_000, medicine_id: alert.medicine_id })
      write(K.snoozed, snoozed)
    }
    return { ok: true }
  },
  async alertDismiss(id) {
    removeAlert(id)
    return { ok: true }
  },
}
