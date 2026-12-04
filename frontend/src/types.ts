export type Severity = 'info' | 'caution' | 'serious' | 'unknown'

export interface Review {
  usage_text: string
  benefits: string
  warnings: string[]
  advice: string
  severity: Severity
  reviewed_at: string
}

export interface Medicine {
  id: number
  name: string
  dose: string
  times: string[]
  quantity: number
  low_threshold: number
  drug_id: number | null
  review: Review | null
}

export interface Patient {
  age: number | null
  sex: string | null
  weight_kg: number | null
  conditions: string
  allergies: string
  other_meds: string
  ai_consent: boolean
}

export interface HistoryRow {
  id: number
  name: string
  dose: string
  taken_at: string
}

export interface Alert {
  id: number
  kind: 'dose' | 'info'
  title: string
  text: string
  created_at: string
  medicine_id?: number
  name?: string
  dose?: string
  benefits?: string
  severity?: Severity
  warnings?: string[]
}

export interface NewMedicine {
  name: string
  dose: string
  times: string[]
  quantity: number
}

export type DoseStatus = 'taken' | 'missed' | 'pending'

export interface AdherenceEvent {
  id: number
  name: string
  dose: string
  due_at: string
  status: DoseStatus
  responded_at: string | null
}

export interface AdherenceByMedicine {
  name: string
  taken: number
  missed: number
  pending: number
  rate: number | null
}

export interface Adherence {
  summary: { days: number; taken: number; missed: number; pending: number; rate: number | null }
  by_medicine: AdherenceByMedicine[]
  events: AdherenceEvent[]
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  text: string
}

export interface ChatReply {
  reply: string
  source: 'ai' | 'offline'
  disclaimer: string
}
