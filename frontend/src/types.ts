export type Severity = 'info' | 'caution' | 'serious' | 'unknown'
export type Role = 'patient' | 'clinician' | 'admin'
export type DoseStatus = 'pending' | 'taken' | 'missed' | 'skipped'
export type Frequency = 'daily' | 'weekly' | 'interval'

export interface User {
  id: number
  email: string
  full_name: string
  role: Role
  timezone: string
  language: 'en' | 'ar'
  email_verified: boolean
}

export interface Review {
  usage_text: string
  benefits: string
  warnings: string[]
  advice: string
  severity: Severity
}

export interface Schedule {
  time: string
  frequency: Frequency
  days_of_week: number[] | null
  interval_days: number | null
}

export interface MedicineInput {
  name: string
  dose: string
  instructions: string
  quantity: number
  low_threshold: number
  start_date: string | null
  end_date: string | null
  schedules: Schedule[]
}

export interface Medicine extends MedicineInput {
  id: number
  times: string[]
  review: Review | null
  review_status: 'queued' | 'done' | 'failed'
}

export interface Dose {
  id: number
  medicine_id: number
  name: string
  dose: string
  due_at: string
  status: DoseStatus
  responded_at: string | null
}

export interface Page<T> {
  items: T[]
  next: number | null
}

export interface HealthProfile {
  age: number | null
  sex: string | null
  weight_kg: number | null
  conditions: string
  allergies: string
  other_meds: string
  ai_consent: boolean
}

export interface Alert {
  id: string
  kind: 'dose' | 'info'
  medicine_id: number
  title: string
  text: string
  created_at: string
  due_at?: string
  name?: string
  dose?: string
  instructions?: string
  benefits?: string
  severity?: Severity
  warnings?: string[]
}

export interface Counts {
  taken: number
  missed: number
  pending: number
  skipped: number
  rate: number | null
}

export interface Adherence {
  summary: Counts & { days: number }
  by_medicine: (Counts & { medicine_id: number; name: string })[]
  events: Dose[]
}

export interface ChatTurn {
  role: 'user' | 'assistant'
  text: string
  source?: 'ai' | 'saved' | 'offline' | 'safety_rule'
  topic?: string
  interaction_risk?: 'none' | 'possible' | 'serious'
  references?: { title: string; url: string }[]
}

export interface ChatReply {
  reply: string
  source: NonNullable<ChatTurn['source']>
  topic: string
  interaction_risk: NonNullable<ChatTurn['interaction_risk']>
  references: { title: string; url: string }[]
  conversation_id: number
}

export interface Conversation {
  id: number
  title: string
  updated_at: string
}

export interface NotificationSettings {
  whatsapp_number: string | null
  whatsapp_verified: boolean
  whatsapp_consent_at: string | null
  whatsapp_enabled: boolean
  whatsapp_available: boolean
  whatsapp_test: boolean
  whatsapp_replies: boolean
  push_browsers: number
  email_enabled: boolean
  followup_minutes: number
  code_pending: boolean
}

export interface NotificationLogRow {
  id: number
  name: string
  due_at: string
  channel: string
  kind: string
  status: string
  error_code: string | null
  created_at: string
}

export interface Device {
  id: number
  name: string
  last_seen_at: string | null
  online: boolean
}

export interface CareLink {
  id: number
  email: string
}

export interface ClinicPatient {
  id: number
  name: string
  timezone: string
  profile: HealthProfile
  adherence: Adherence
}
