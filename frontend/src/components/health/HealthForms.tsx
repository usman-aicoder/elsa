import { useState, type FormEvent } from 'react'
import type { HealthKind, PersonHealth } from '../../api/client'
import { inputClass, primaryButton, quietButton } from '../../forms/FormParts'
import { useAddReading, useSetGoal } from '../../hooks/useHealth'
import { KINDS, label, unit } from './healthKinds'

export function Goals({ person }: { person: PersonHealth }) {
  const set = useSetGoal()
  const [kind, setKind] = useState<HealthKind>('calories')
  const [value, setValue] = useState('')
  const [high, setHigh] = useState('')
  const [by, setBy] = useState('')

  function submit(ev: FormEvent) {
    ev.preventDefault()
    if (!value.trim()) return
    set.mutate(
      {
        person: person.name,
        kind,
        value: value.replace(',', '.'),
        high: kind === 'sugar' && high ? high.replace(',', '.') : null,
        by: kind === 'weight' && by ? by : null,
      },
      { onSuccess: () => (setValue(''), setHigh(''), setBy('')) },
    )
  }

  return (
    <section aria-label={`${person.name} goals`} className="space-y-3">
      {person.goals.length === 0 && <p className="text-slate-600">No goals yet.</p>}
      <ul className="divide-y divide-slate-200/70">
        {person.goals.map((g) => (
          <li key={g.kind} className="flex items-center justify-between gap-2 py-2">
            <span className="text-slate-700">
              <span className="font-medium text-slate-800">{label(g.kind)}:</span> {g.text}
            </span>
            <button
              type="button"
              className={quietButton}
              aria-label={`Remove ${person.name}'s ${g.kind} goal`}
              onClick={() => set.mutate({ person: person.name, kind: g.kind, value: null })}
            >
              Remove
            </button>
          </li>
        ))}
      </ul>
      <form
        onSubmit={submit}
        className="flex flex-wrap items-end gap-2"
        aria-label={`Set a goal for ${person.name}`}
      >
        <select
          className={inputClass}
          value={kind}
          onChange={(e) => setKind(e.target.value as HealthKind)}
          aria-label="Goal for"
        >
          {KINDS.map((k) => (
            <option key={k.value} value={k.value}>
              {k.label}
            </option>
          ))}
        </select>
        <input
          className={`${inputClass} w-24`}
          inputMode="decimal"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          aria-label={kind === 'sugar' ? 'From' : 'Goal'}
          placeholder={kind === 'sugar' ? '4.0' : unit(kind)}
        />
        {kind === 'sugar' && (
          <input
            className={`${inputClass} w-24`}
            inputMode="decimal"
            value={high}
            onChange={(e) => setHigh(e.target.value)}
            aria-label="To"
            placeholder="7.0"
          />
        )}
        {kind === 'weight' && (
          <input
            type="date"
            className={inputClass}
            value={by}
            onChange={(e) => setBy(e.target.value)}
            aria-label="By"
          />
        )}
        <button className={primaryButton} disabled={set.isPending}>
          Set goal
        </button>
      </form>
      {set.isError && (
        <p role="alert" className="text-rose-800">
          {set.error.message}
        </p>
      )}
    </section>
  )
}

export function AddReading({ person }: { person: string }) {
  const add = useAddReading()
  const [kind, setKind] = useState<HealthKind>('weight')
  const [value, setValue] = useState('')
  const [note, setNote] = useState('')

  function submit(ev: FormEvent) {
    ev.preventDefault()
    if (!value.trim()) return
    add.mutate(
      { person, kind, value: value.replace(',', '.'), note: note.trim() },
      { onSuccess: () => (setValue(''), setNote('')) },
    )
  }

  return (
    <form
      onSubmit={submit}
      className="flex flex-wrap items-end gap-2"
      aria-label={`Log for ${person}`}
    >
      <select
        className={inputClass}
        value={kind}
        onChange={(e) => setKind(e.target.value as HealthKind)}
        aria-label="What"
      >
        {KINDS.map((k) => (
          <option key={k.value} value={k.value}>
            {k.label}
          </option>
        ))}
      </select>
      <input
        className={`${inputClass} w-24`}
        inputMode="decimal"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        aria-label="Value"
        placeholder={unit(kind)}
      />
      <input
        className={`${inputClass} min-w-28 flex-1`}
        value={note}
        onChange={(e) => setNote(e.target.value)}
        aria-label="Note"
        placeholder={kind === 'sugar' ? 'fasting, after lunch…' : 'note (optional)'}
      />
      <button className={primaryButton} disabled={add.isPending}>
        Log
      </button>
      {add.isError && (
        <p role="alert" className="w-full text-rose-800">
          {add.error.message}
        </p>
      )}
    </form>
  )
}
