import type { AdherenceEvent, DoseStatus, Medicine } from '../types'

export type SlotStatus = DoseStatus | 'upcoming' | 'unrecorded'

export interface Slot {
  key: string
  medicine_id: number
  name: string
  dose: string
  time: string
  status: SlotStatus
}

const pad = (n: number) => String(n).padStart(2, '0')
export const dateKey = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`

// جدول جرعات اليوم: كل دواء بكل وقت، وحالته (مأخوذة، فائتة، بالانتظار، قادمة).
// unrecorded = مرّ وقتها بدون تسجيل (مثلاً الصفحة كانت مسكّرة والـ backend غير متصل).
export function buildSlots(meds: Medicine[], events: AdherenceEvent[], now: Date): Slot[] {
  const today = dateKey(now)
  const nowHm = `${pad(now.getHours())}:${pad(now.getMinutes())}`
  const slots: Slot[] = []
  for (const m of meds) {
    for (const t of m.times) {
      const ev = events.find((e) => e.name === m.name && e.due_at.startsWith(`${today}T${t}`))
      const status: SlotStatus = ev ? ev.status : t > nowHm ? 'upcoming' : 'unrecorded'
      slots.push({ key: `${m.id}-${t}`, medicine_id: m.id, name: m.name, dose: m.dose, time: t, status })
    }
  }
  return slots.sort((a, b) => a.time.localeCompare(b.time) || a.name.localeCompare(b.name))
}

export function minutesUntil(time: string, now: Date): number {
  const [h, m] = time.split(':').map(Number)
  return h * 60 + m - (now.getHours() * 60 + now.getMinutes())
}

export function formatIn(min: number): string {
  if (min < 1) return 'now'
  if (min < 60) return `in ${min} min`
  const h = Math.floor(min / 60)
  const r = min % 60
  return r ? `in ${h} h ${r} min` : `in ${h} h`
}
