import { Search } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import type { CircleEvent, CircleEventIn, EventCategory, Person } from '../api/client'
import { CATEGORIES } from '../circles'
import { useSubmit } from '../hooks/useSubmit'
import { ConfirmDelete, Field, FormActions, inputClass } from './FormParts'

type Props = {
  people: Person[]
  initial?: CircleEvent
  /** Who joins a new event, e.g. the person whose page it was added from. */
  defaultPeople?: string[]
  onSave: (body: CircleEventIn) => Promise<unknown>
  onCancel?: () => void
  onDelete?: () => void
}

/** Search box above the people once there are more than this many. */
const SEARCH_FROM = 12

const chip = (on: boolean) =>
  `inline-flex min-h-10 items-center rounded-full border px-3.5 text-sm font-medium transition ${
    on
      ? 'border-sky-500 bg-sky-500/10 text-sky-800'
      : 'border-slate-900/10 bg-white/70 text-slate-700 hover:border-slate-900/20'
  }`

/**
 * An appointment, meeting, trip or visit with people from my circles (CIRCLES.md §2.5).
 * Every field is optional so it is quick to jot down and fill in later.
 */
export default function CircleEventForm({
  people,
  initial,
  defaultPeople = [],
  onSave,
  onCancel,
  onDelete,
}: Props) {
  const [category, setCategory] = useState<EventCategory>(initial?.category ?? '')
  const [title, setTitle] = useState(initial?.title ?? '')
  const [date, setDate] = useState(initial?.date ?? '')
  const [time, setTime] = useState(initial?.time?.slice(0, 5) ?? '')
  const [place, setPlace] = useState(initial?.place ?? '')
  const [who, setWho] = useState<string[]>(initial?.people ?? defaultPeople)
  const [note, setNote] = useState(initial?.note ?? '')
  const [search, setSearch] = useState('')
  const [empty, setEmpty] = useState(false)
  const { saving, error, run } = useSubmit()

  const toggle = (id: string) =>
    setWho((now) => (now.includes(id) ? now.filter((x) => x !== id) : [...now, id]))
  const shown = people.filter(
    (p) => who.includes(p.id) || p.name.toLowerCase().includes(search.trim().toLowerCase()),
  )

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    // '|' separates fields in circles.md, so it is written as '/'
    const clean = (text: string) => text.replace(/\|/g, '/').trim()
    const body: CircleEventIn = {
      category,
      title: clean(title),
      date: date || null,
      time: time || null,
      place: clean(place),
      people: who,
      note: clean(note),
    }
    const nothing =
      !body.category && !body.title && !body.date && !body.place && !body.note && !who.length
    setEmpty(nothing)
    if (!nothing) await run(() => onSave(body))
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label={initial ? 'Edit event' : 'Add event'}
      className="grid grid-cols-2 gap-x-3 gap-y-4"
    >
      <fieldset className="col-span-2">
        <legend className="mb-1.5 px-1 text-[13px] font-medium text-slate-700">Kind</legend>
        <div className="flex flex-wrap gap-2">
          {CATEGORIES.map((c) => (
            <button
              key={c.value}
              type="button"
              aria-pressed={category === c.value}
              className={chip(category === c.value)}
              onClick={() => setCategory(category === c.value ? '' : c.value)}
            >
              {c.label}
            </button>
          ))}
        </div>
      </fieldset>
      <Field label="Title" className="col-span-2">
        <input
          className={inputClass}
          value={title}
          maxLength={80}
          placeholder="e.g. Trip to Lahore"
          onChange={(e) => setTitle(e.target.value)}
        />
      </Field>
      <Field label="Date">
        <input
          type="date"
          className={inputClass}
          value={date}
          onChange={(e) => setDate(e.target.value)}
        />
      </Field>
      <Field label="Time">
        <input
          type="time"
          className={inputClass}
          value={time}
          onChange={(e) => setTime(e.target.value)}
        />
      </Field>
      <Field label="Place" className="col-span-2">
        <input
          className={inputClass}
          value={place}
          maxLength={80}
          placeholder="e.g. Karolinska, Lahore, Grandma's house"
          onChange={(e) => setPlace(e.target.value)}
        />
      </Field>
      <fieldset className="col-span-2">
        <legend className="mb-1.5 px-1 text-[13px] font-medium text-slate-700">
          Who joins{who.length > 0 && ` (${who.length})`}
        </legend>
        {people.length === 0 ? (
          <p className="px-1 text-sm text-slate-500">Add people to your circles first.</p>
        ) : (
          <>
            {people.length > SEARCH_FROM && (
              <label className="relative mb-2 block">
                <span className="sr-only">Find people</span>
                <Search
                  className="pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  placeholder="Find people"
                  className={`${inputClass} min-h-10 py-2 pl-10`}
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </label>
            )}
            <div className="flex max-h-44 flex-wrap gap-2 overflow-y-auto">
              {shown.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  aria-pressed={who.includes(p.id)}
                  className={chip(who.includes(p.id))}
                  onClick={() => toggle(p.id)}
                >
                  {p.name}
                </button>
              ))}
            </div>
          </>
        )}
      </fieldset>
      <Field label="Note" className="col-span-2">
        <textarea
          className={`${inputClass} min-h-20`}
          value={note}
          maxLength={300}
          rows={2}
          placeholder="Anything important: what to bring, tickets, who drives…"
          onChange={(e) => setNote(e.target.value)}
        />
      </Field>
      {empty && (
        <p role="alert" className="col-span-2 px-1 text-sm text-rose-700">
          Fill in at least one field.
        </p>
      )}
      <div className="col-span-2 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <FormActions saving={saving} error={error} onCancel={onCancel} />
        </div>
        {onDelete && (
          <div className="pt-1">
            <ConfirmDelete what={title.trim() || 'this event'} onConfirm={onDelete} />
          </div>
        )}
      </div>
    </form>
  )
}
