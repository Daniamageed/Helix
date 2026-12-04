import { useEffect, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { api, backendMode } from '../api'
import PageShell from '../components/PageShell'
import { ErrorNote, Field, cardClass, errorText, inputClass, primaryBtn } from '../components/ui'
import type { Patient as PatientData } from '../types'

interface FormState {
  age: string
  sex: string
  weight: string
  conditions: string
  allergies: string
  other_meds: string
  consent: boolean
}

const empty: FormState = {
  age: '',
  sex: '',
  weight: '',
  conditions: '',
  allergies: '',
  other_meds: '',
  consent: false,
}

type FieldEvent = ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>

export default function PatientProfile() {
  const [form, setForm] = useState<FormState>(empty)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .getPatient()
      .then((p) =>
        setForm({
          age: p.age == null ? '' : String(p.age),
          sex: p.sex ?? '',
          weight: p.weight_kg == null ? '' : String(p.weight_kg),
          conditions: p.conditions,
          allergies: p.allergies,
          other_meds: p.other_meds,
          consent: p.ai_consent,
        }),
      )
      .catch((e: unknown) => setError(errorText(e)))
  }, [])

  const set = (key: keyof FormState) => (e: FieldEvent) => {
    setSaved(false)
    setForm((f) => ({ ...f, [key]: e.target.value }))
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setError('')

    let age: number | null = null
    if (form.age.trim() !== '') {
      age = Number(form.age)
      if (!Number.isInteger(age) || age < 0 || age > 120) {
        setError('Age must be a whole number between 0 and 120.')
        return
      }
    }
    let weight: number | null = null
    if (form.weight.trim() !== '') {
      weight = Number(form.weight)
      if (!Number.isFinite(weight) || weight <= 0 || weight > 500) {
        setError('Weight must be a number in kilograms, like 62.')
        return
      }
    }

    const payload: PatientData = {
      age,
      sex: form.sex || null,
      weight_kg: weight,
      conditions: form.conditions.trim(),
      allergies: form.allergies.trim(),
      other_meds: form.other_meds.trim(),
      ai_consent: form.consent,
    }

    setSaving(true)
    try {
      await api.savePatient(payload)
      setSaved(true)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <PageShell
      title="Your health profile"
      intro="Your medicines are checked against this information. No name is stored, and you can leave anything blank."
    >
      <form onSubmit={onSubmit} className={`${cardClass} space-y-5`}>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Age">
            <input
              className={inputClass}
              inputMode="numeric"
              placeholder="e.g. 34"
              value={form.age}
              onChange={set('age')}
            />
          </Field>
          <Field label="Sex">
            <select className={inputClass} value={form.sex} onChange={set('sex')}>
              <option value="" className="text-black">
                Prefer not to say
              </option>
              <option value="F" className="text-black">
                Female
              </option>
              <option value="M" className="text-black">
                Male
              </option>
            </select>
          </Field>
          <Field label="Weight (kg)">
            <input
              className={inputClass}
              inputMode="decimal"
              placeholder="e.g. 62"
              value={form.weight}
              onChange={set('weight')}
            />
          </Field>
        </div>

        <Field label="Health conditions" hint="Separate with commas.">
          <textarea
            className={`${inputClass} min-h-20`}
            placeholder="e.g. asthma, high blood pressure"
            value={form.conditions}
            onChange={set('conditions')}
          />
        </Field>

        <Field label="Allergies" hint="Medicines or foods you react to. Separate with commas.">
          <input
            className={inputClass}
            placeholder="e.g. penicillin"
            value={form.allergies}
            onChange={set('allergies')}
          />
        </Field>

        <Field label="Other medicines you take" hint="Including ones not added here.">
          <input
            className={inputClass}
            placeholder="e.g. metformin"
            value={form.other_meds}
            onChange={set('other_meds')}
          />
        </Field>

        <label className="flex items-start gap-3 text-sm text-navy-100 leading-relaxed">
          <input
            type="checkbox"
            className="mt-1 size-4 accent-white"
            checked={form.consent}
            onChange={(e) => {
              setSaved(false)
              setForm((f) => ({ ...f, consent: e.target.checked }))
            }}
          />
          <span>
            I agree to share this information, without my name, with the AI service that checks my
            medicines. If I don&apos;t agree, only the medicine name is sent.
          </span>
        </label>

        <ErrorNote message={error} />

        <div className="flex flex-wrap items-center gap-4">
          <button type="submit" className={primaryBtn} disabled={saving}>
            {saving ? 'Saving…' : 'Save profile'}
          </button>
          {saved && (
            <span role="status" className="text-sm text-navy-100/80">
              Saved.
            </span>
          )}
        </div>

        {!backendMode && (
          <p className="text-xs text-navy-400">
            Stored on this device only, until the backend is connected.
          </p>
        )}
      </form>
    </PageShell>
  )
}
