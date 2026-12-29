import { useState, type FormEvent } from 'react'
import type { CircleOverview, Person, PersonIn } from '../api/client'
import { slotColour } from '../circles'
import { useSubmit } from '../hooks/useSubmit'
import { Field, FormActions, inputClass, ToggleChip } from './FormParts'
import type { Errors } from './validate'

type Props = {
  circles: CircleOverview[]
  onSave: (body: PersonIn) => Promise<unknown>
  initial?: Person
  /** Circles ticked for a new person (e.g. "Add person" inside the Family circle). */
  defaultCircles?: string[]
  today: string
  onCancel?: () => void
}

const MONTHS = Array.from({ length: 12 }, (_, i) =>
  new Date(2000, i, 1).toLocaleString('en-GB', { month: 'long' }),
)
const pad = (n: number | string) => String(n).padStart(2, '0')

export default function PersonForm({
  circles,
  onSave,
  initial,
  defaultCircles = [],
  today,
  onCancel,
}: Props) {
  const born = /^(?:(\d{4})-)?(\d{2})-(\d{2})$/.exec(initial?.birthday ?? '')
  const [name, setName] = useState(initial?.name ?? '')
  const [noYear, setNoYear] = useState(!!born && !born[1])
  const [fullDate, setFullDate] = useState(born?.[1] ? initial!.birthday : '')
  const [month, setMonth] = useState(born ? String(Number(born[2])) : '')
  const [day, setDay] = useState(born ? String(Number(born[3])) : '')
  const [phone, setPhone] = useState(initial?.phone ?? '')
  const [inCircles, setInCircles] = useState<string[]>(initial?.circles ?? defaultCircles)
  const [note, setNote] = useState(initial?.note ?? '')
  const [errors, setErrors] = useState<Errors>({})
  const { saving, error, run } = useSubmit()

  function birthday(): string {
    if (!noYear) return fullDate
    if (!month && !day) return ''
    return `${pad(month)}-${pad(day)}`
  }

  function validate(): Errors {
    const found: Errors = {}
    if (!name.trim()) found.name = 'Write a name'
    if (noYear && (!month || !day) && (month || day)) found.birthday = 'Choose a day and a month'
    else if (noYear && month && day) {
      const d = new Date(2000, Number(month) - 1, Number(day))
      if (d.getMonth() !== Number(month) - 1) found.birthday = 'That day does not exist'
    } else if (!noYear && fullDate && fullDate > today) {
      found.birthday = 'A birthday cannot be in the future'
    }
    if (!/^[0-9+()\- ]*$/.test(phone)) found.phone = 'Only digits, spaces and + - ( )'
    return found
  }

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    const found = validate()
    setErrors(found)
    if (Object.keys(found).length > 0) return
    const body: PersonIn = {
      name: name.trim(),
      birthday: birthday(),
      phone: phone.trim(),
      circles: inCircles,
      note: note.trim(),
    }
    if ((await run(() => onSave(body))) && !initial) {
      setName('')
      setFullDate('')
      setMonth('')
      setDay('')
      setPhone('')
      setNote('')
    }
  }

  const toggle = (id: string, on: boolean) =>
    setInCircles((now) => (on ? [...now, id] : now.filter((c) => c !== id)))

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label={initial ? `Edit ${initial.name}` : 'Add person'}
      className="grid grid-cols-2 gap-x-3 gap-y-4"
    >
      <Field label="Name" error={errors.name} className="col-span-2">
        <input
          className={inputClass}
          value={name}
          maxLength={60}
          autoComplete="off"
          aria-invalid={!!errors.name}
          onChange={(e) => setName(e.target.value)}
        />
      </Field>

      <div className="col-span-2 grid gap-2">
        <div className="flex flex-wrap items-end gap-3">
          {noYear ? (
            <>
              <Field label="Day" className="w-24">
                <select
                  className={`${inputClass} field-select`}
                  value={day}
                  aria-invalid={!!errors.birthday}
                  onChange={(e) => setDay(e.target.value)}
                >
                  <option value="">—</option>
                  {Array.from({ length: 31 }, (_, i) => (
                    <option key={i + 1} value={i + 1}>
                      {i + 1}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Month" className="min-w-36 flex-1">
                <select
                  className={`${inputClass} field-select`}
                  value={month}
                  aria-invalid={!!errors.birthday}
                  onChange={(e) => setMonth(e.target.value)}
                >
                  <option value="">—</option>
                  {MONTHS.map((m, i) => (
                    <option key={m} value={i + 1}>
                      {m}
                    </option>
                  ))}
                </select>
              </Field>
            </>
          ) : (
            <Field label="Birthday" className="min-w-44 flex-1">
              <input
                type="date"
                className={inputClass}
                value={fullDate}
                max={today}
                aria-invalid={!!errors.birthday}
                onChange={(e) => setFullDate(e.target.value)}
              />
            </Field>
          )}
          <ToggleChip
            label="Year unknown"
            checked={noYear}
            onChange={(on) => {
              setNoYear(on)
              if (on && fullDate) {
                setMonth(String(Number(fullDate.slice(5, 7))))
                setDay(String(Number(fullDate.slice(8, 10))))
              }
            }}
          />
        </div>
        {errors.birthday && (
          <p role="alert" className="px-1 text-xs text-rose-700">
            {errors.birthday}
          </p>
        )}
      </div>

      <Field label="Phone" error={errors.phone} className="col-span-2">
        <input
          type="tel"
          inputMode="tel"
          autoComplete="off"
          placeholder="+46 70 123 45 67"
          className={inputClass}
          value={phone}
          maxLength={30}
          aria-invalid={!!errors.phone}
          onChange={(e) => setPhone(e.target.value)}
        />
      </Field>

      {circles.length > 0 && (
        <fieldset className="col-span-2">
          <legend className="mb-1.5 px-1 text-[13px] font-medium text-slate-700">Circles</legend>
          <div className="flex flex-wrap gap-2">
            {circles.map((c) => (
              <span key={c.id} className="relative">
                <ToggleChip
                  label={c.name}
                  checked={inCircles.includes(c.id)}
                  onChange={(on) => toggle(c.id, on)}
                />
                <span
                  aria-hidden="true"
                  className="pointer-events-none absolute right-2 top-2 size-2 rounded-full"
                  style={{ background: slotColour(c.slot).from }}
                />
              </span>
            ))}
          </div>
        </fieldset>
      )}

      <Field label="Note (optional)" className="col-span-2">
        <textarea
          rows={2}
          maxLength={200}
          className={inputClass}
          value={note}
          onChange={(e) => setNote(e.target.value.replace(/\n/g, ' '))}
        />
      </Field>

      <FormActions
        saving={saving}
        error={error}
        onCancel={onCancel}
        label={initial ? 'Save' : 'Add person'}
      />
    </form>
  )
}
