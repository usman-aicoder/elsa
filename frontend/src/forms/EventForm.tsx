import { useState, type FormEvent } from 'react'
import type { CalendarEvent, EventIn } from '../api/client'
import { hhmm } from '../format'
import { useSubmit } from '../hooks/useSubmit'
import { Field, FormActions, inputClass, ToggleChip } from './FormParts'
import { validateEvent, type Errors, type EventValues } from './validate'

type Props = {
  initial?: CalendarEvent
  /** Starting values from a chat card; the user can change them before saving. */
  draft?: Partial<EventValues>
  defaultDate: string
  onSave: (body: EventIn) => Promise<unknown>
  onCancel?: () => void
}

function fromEvent(e: CalendarEvent | undefined, defaultDate: string): EventValues {
  return {
    date: e?.date ?? defaultDate,
    allDay: e?.all_day ?? false,
    start: hhmm(e?.start),
    end: hhmm(e?.end),
    title: e?.title ?? '',
    place: e?.place ?? '',
  }
}

export default function EventForm({ initial, draft, defaultDate, onSave, onCancel }: Props) {
  const [v, setV] = useState(() => ({ ...fromEvent(initial, defaultDate), ...draft }))
  const [errors, setErrors] = useState<Errors>({})
  const { saving, error, run } = useSubmit()
  const set = (patch: Partial<EventValues>) => setV((old) => ({ ...old, ...patch }))

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    const found = validateEvent(v)
    setErrors(found)
    if (Object.keys(found).length > 0) return
    const ok = await run(() =>
      onSave({
        date: v.date,
        all_day: v.allDay,
        start: v.allDay ? null : v.start,
        end: v.allDay || !v.end ? null : v.end,
        title: v.title.trim(),
        place: v.place.trim(),
      }),
    )
    if (ok && !initial) setV(fromEvent(undefined, v.date))
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label={initial ? 'Edit event' : 'Add event'}
      className="grid grid-cols-2 gap-x-3 gap-y-4 @xl:grid-cols-4"
    >
      <Field label="Title" error={errors.title} className="col-span-2">
        <input
          className={inputClass}
          value={v.title}
          aria-invalid={!!errors.title}
          onChange={(e) => set({ title: e.target.value })}
        />
      </Field>
      <Field label="Place (optional)" error={errors.place} className="col-span-2">
        <input
          className={inputClass}
          value={v.place}
          aria-invalid={!!errors.place}
          onChange={(e) => set({ place: e.target.value })}
        />
      </Field>
      <Field label="Date" error={errors.date}>
        <input
          type="date"
          className={inputClass}
          value={v.date}
          aria-invalid={!!errors.date}
          onChange={(e) => set({ date: e.target.value })}
        />
      </Field>
      <Field label="Start" error={errors.start}>
        <input
          type="time"
          className={inputClass}
          value={v.start}
          disabled={v.allDay}
          aria-invalid={!!errors.start}
          onChange={(e) => set({ start: e.target.value })}
        />
      </Field>
      <Field label="End (optional)" error={errors.end}>
        <input
          type="time"
          className={inputClass}
          value={v.end}
          disabled={v.allDay}
          aria-invalid={!!errors.end}
          onChange={(e) => set({ end: e.target.value })}
        />
      </Field>
      <div className="self-end">
        <ToggleChip label="All day" checked={v.allDay} onChange={(allDay) => set({ allDay })} />
      </div>
      <FormActions saving={saving} error={error} onCancel={onCancel} />
    </form>
  )
}
