import { useState, type FormEvent } from 'react'
import type { Reminder, ReminderIn } from '../api/client'
import { hhmm, WEEKDAYS } from '../format'
import { useSubmit } from '../hooks/useSubmit'
import { Field, FormActions, inputClass } from './FormParts'
import { validateReminder, type Errors, type ReminderValues } from './validate'

type Props = {
  initial?: Reminder
  draft?: Partial<ReminderValues>
  defaultDate: string
  onSave: (body: ReminderIn) => Promise<unknown>
  onCancel?: () => void
}

function fromReminder(r: Reminder | undefined, defaultDate: string): ReminderValues {
  return {
    kind: r?.kind ?? 'once',
    date: r?.date ?? defaultDate,
    weekday: r?.weekday != null ? String(r.weekday) : '0',
    time: hhmm(r?.time),
    text: r?.text ?? '',
  }
}

export default function ReminderForm({ initial, draft, defaultDate, onSave, onCancel }: Props) {
  const [v, setV] = useState(() => ({ ...fromReminder(initial, defaultDate), ...draft }))
  const [errors, setErrors] = useState<Errors>({})
  const { saving, error, run } = useSubmit()
  const set = (patch: Partial<ReminderValues>) => setV((old) => ({ ...old, ...patch }))

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    const found = validateReminder(v)
    setErrors(found)
    if (Object.keys(found).length > 0) return
    const ok = await run(() =>
      onSave({
        kind: v.kind,
        date: v.kind === 'once' ? v.date : null,
        weekday: v.kind === 'weekly' ? Number(v.weekday) : null,
        time: v.time || null,
        text: v.text.trim(),
      }),
    )
    if (ok && !initial) setV(fromReminder(undefined, defaultDate))
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label={initial ? 'Edit reminder' : 'Add reminder'}
      className="grid grid-cols-2 gap-x-3 gap-y-4 @xl:grid-cols-4"
    >
      <Field label="Reminder" error={errors.text} className="col-span-2 @xl:col-span-4">
        <input
          className={inputClass}
          value={v.text}
          aria-invalid={!!errors.text}
          onChange={(e) => set({ text: e.target.value })}
        />
      </Field>
      <Field label="Repeats">
        <select
          className={`${inputClass} field-select`}
          value={v.kind}
          onChange={(e) => set({ kind: e.target.value as ReminderValues['kind'] })}
        >
          <option value="once">Once</option>
          <option value="daily">Every day</option>
          <option value="weekly">Every week</option>
        </select>
      </Field>
      {v.kind === 'once' && (
        <Field label="Date" error={errors.date}>
          <input
            type="date"
            className={inputClass}
            value={v.date}
            aria-invalid={!!errors.date}
            onChange={(e) => set({ date: e.target.value })}
          />
        </Field>
      )}
      {v.kind === 'weekly' && (
        <Field label="Day" error={errors.weekday}>
          <select
            className={`${inputClass} field-select`}
            value={v.weekday}
            onChange={(e) => set({ weekday: e.target.value })}
          >
            {WEEKDAYS.map((d, i) => (
              <option key={d} value={i}>
                {d}
              </option>
            ))}
          </select>
        </Field>
      )}
      <Field label={v.kind === 'once' ? 'Time (optional)' : 'Time'} error={errors.time}>
        <input
          type="time"
          className={inputClass}
          value={v.time}
          aria-invalid={!!errors.time}
          onChange={(e) => set({ time: e.target.value })}
        />
      </Field>
      <FormActions saving={saving} error={error} onCancel={onCancel} />
    </form>
  )
}
