import {
  Cake,
  Heart,
  UsersRound,
  CalendarHeart,
  CalendarPlus,
  Check,
  Copy,
  MessageSquare,
  Phone,
  Plus,
  Search,
  StickyNote,
  UserPlus,
  Users,
  X,
} from 'lucide-react'
import { useState, type DragEvent, type ReactNode } from 'react'
import type { CircleEvent, CircleOverview, Person } from '../api/client'
import {
  birthdayInfo,
  birthdayWhen,
  eventTitle,
  initials,
  MAX_CIRCLES,
  slotColour,
  slotGradient,
  smsHref,
  telHref,
  useCircleActions,
  useCircles,
} from '../circles'
import CircleEventList from '../components/CircleEvents'
import PageHeader from '../components/PageHeader'
import { Motto, StatRow } from '../components/ui/StatTile'
import Tile, { Empty } from '../components/Tile'
import Sheet from '../components/ui/Sheet'
import {
  ConfirmDelete,
  EditButton,
  Field,
  FormActions,
  inputClass,
  primaryButton,
  quietButton,
} from '../forms/FormParts'
import CircleEventForm from '../forms/CircleEventForm'
import PersonForm from '../forms/PersonForm'
import { useSubmit } from '../hooks/useSubmit'
import { useToday } from '../hooks/useToday'

const DRAG_TYPE = 'application/x-elsa-people'

const smallButton =
  'inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full bg-sky-500/10 px-3.5 text-sm font-medium text-sky-800 transition hover:bg-sky-500/20'

type Open =
  | { kind: 'person'; id: string; editing?: boolean }
  | { kind: 'add'; circles?: string[] }
  | { kind: 'circle'; id: string }
  | { kind: 'new'; people: string[] }
  | { kind: 'event'; id?: string; people?: string[]; back?: string } // back: the person sheet
  | null

function Avatar({ name, slot, size = 'md' }: { name: string; slot?: number; size?: 'md' | 'lg' }) {
  return (
    <span
      aria-hidden="true"
      className={`grid shrink-0 place-items-center rounded-full font-semibold tracking-wide text-[#fff] shadow-[inset_0_-2px_6px_rgb(0_0_0/0.15)] ${
        size === 'lg' ? 'size-16 text-xl' : 'size-11 text-sm'
      }`}
      style={{ background: slotGradient(slot) }}
    >
      {initials(name)}
    </span>
  )
}

function Dots({ ids, byId }: { ids: string[]; byId: Map<string, CircleOverview> }) {
  if (ids.length === 0) return <span className="text-xs text-slate-500">Not in a circle</span>
  return (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-slate-600">
      {ids.map((id) => {
        const c = byId.get(id)
        if (!c) return null
        return (
          <span key={id} className="inline-flex items-center gap-1">
            <span
              aria-hidden="true"
              className="size-2 rounded-full"
              style={{ background: slotColour(c.slot).from }}
            />
            {c.name}
          </span>
        )
      })}
    </span>
  )
}

function readDrop(e: DragEvent): string[] {
  try {
    const ids = JSON.parse(e.dataTransfer.getData(DRAG_TYPE) || '[]')
    return Array.isArray(ids) ? ids.filter((x) => typeof x === 'string') : []
  } catch {
    return []
  }
}

/** A round circle like Google+ had: name, count, and a drop target. */
function Bubble({
  label,
  name,
  count,
  slot,
  onClick,
  onDropPeople,
  dashed = false,
  hint,
}: {
  label: string
  name: ReactNode
  count?: number
  slot?: number
  onClick: () => void
  onDropPeople: (ids: string[]) => void
  dashed?: boolean
  hint?: string
}) {
  const [over, setOver] = useState(false)
  return (
    <li className="flex justify-center">
      <button
        type="button"
        aria-label={label}
        onClick={onClick}
        onDragOver={(e) => {
          if (!e.dataTransfer.types.includes(DRAG_TYPE)) return
          e.preventDefault()
          e.dataTransfer.dropEffect = 'copy'
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          setOver(false)
          const ids = readDrop(e)
          if (ids.length) onDropPeople(ids)
        }}
        className={`group relative grid size-[6.5rem] place-items-center rounded-full p-1.5 transition duration-200 sm:size-32 sm:p-2 lg:size-36 ${
          dashed
            ? 'border-2 border-dashed border-slate-900/25 bg-white/40 hover:border-sky-500 hover:bg-white/60'
            : 'bg-white/45 shadow-[0_10px_30px_-12px_rgb(15_23_42/0.45)] ring-1 ring-slate-900/5 hover:-translate-y-0.5'
        } ${over ? 'scale-110 ring-[6px] ring-sky-500/50' : ''}`}
      >
        {dashed ? (
          <span className="flex flex-col items-center gap-1 px-3 text-center text-xs font-medium text-slate-600">
            <Plus className="size-6 text-slate-500 group-hover:text-sky-700" aria-hidden="true" />
            {name}
          </span>
        ) : (
          <span
            className="flex size-full flex-col items-center justify-center rounded-full px-3 text-center text-[#fff] shadow-[inset_0_-6px_14px_rgb(0_0_0/0.18),inset_0_2px_6px_rgb(255_255_255/0.25)]"
            style={{ background: slotGradient(slot), textShadow: '0 1px 2px rgb(0 0 0 / 0.3)' }}
          >
            <span className="line-clamp-2 text-xs font-semibold leading-tight sm:text-sm">
              {name}
            </span>
            <span className="figure mt-0.5 text-xl font-semibold leading-none sm:text-3xl">
              {count}
            </span>
          </span>
        )}
        {hint && (
          <span className="absolute -bottom-2 rounded-full bg-slate-900 px-2.5 py-0.5 text-[11px] font-semibold text-white shadow">
            {hint}
          </span>
        )}
      </button>
    </li>
  )
}

function DetailRow({
  icon: Icon,
  label,
  children,
}: {
  icon: typeof Cake
  label: string
  children: ReactNode
}) {
  return (
    <div className="flex gap-3 rounded-2xl bg-slate-900/[0.03] px-4 py-3">
      <Icon className="mt-0.5 size-4 shrink-0 text-slate-500" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="text-xs font-medium text-slate-500">{label}</p>
        <div className="mt-0.5 text-[15px] text-slate-900">{children}</div>
      </div>
    </div>
  )
}

function PersonDetails({
  person,
  byId,
  byPerson,
  events,
  today,
  onEdit,
  onDelete,
  onOpenEvent,
  onAddEvent,
}: {
  person: Person
  byId: Map<string, CircleOverview>
  byPerson: Map<string, Person>
  events: CircleEvent[]
  today: string
  onEdit: () => void
  onDelete: () => void
  onOpenEvent: (e: CircleEvent) => void
  onAddEvent: () => void
}) {
  const theirs = events.filter((e) => e.people.includes(person.id))
  const [copied, setCopied] = useState(false)
  const birthday = person.birthday ? birthdayInfo(person.birthday, today) : null
  const firstSlot = byId.get(person.circles[0])?.slot
  const canCopy = typeof navigator !== 'undefined' && !!navigator.clipboard
  const pill =
    'inline-flex h-9 items-center gap-1.5 rounded-full bg-sky-500/10 px-3.5 text-sm font-medium text-sky-800 transition hover:bg-sky-500/20'
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-4">
        <Avatar name={person.name} slot={firstSlot} size="lg" />
        <Dots ids={person.circles} byId={byId} />
      </div>
      <div className="space-y-2">
        <DetailRow icon={Cake} label="Birthday">
          {birthday ? (
            <>
              {birthday.label}
              <span className="block text-sm text-slate-600">{birthdayWhen(birthday)}</span>
            </>
          ) : (
            <span className="text-slate-500">Not added</span>
          )}
        </DetailRow>
        <DetailRow icon={Phone} label="Phone">
          {person.phone ? (
            <>
              <span className="tabular-nums">{person.phone}</span>
              <span className="mt-2 flex flex-wrap gap-2">
                <a href={telHref(person.phone)} className={pill}>
                  <Phone className="size-3.5" aria-hidden="true" />
                  Call
                </a>
                <a href={smsHref(person.phone)} className={pill}>
                  <MessageSquare className="size-3.5" aria-hidden="true" />
                  Message
                </a>
                {canCopy && (
                  <button
                    type="button"
                    className={pill}
                    onClick={() =>
                      navigator.clipboard.writeText(person.phone).then(
                        () => setCopied(true),
                        () => undefined,
                      )
                    }
                  >
                    {copied ? (
                      <Check className="size-3.5" aria-hidden="true" />
                    ) : (
                      <Copy className="size-3.5" aria-hidden="true" />
                    )}
                    {copied ? 'Copied' : 'Copy'}
                  </button>
                )}
              </span>
            </>
          ) : (
            <span className="text-slate-500">Not added</span>
          )}
        </DetailRow>
        {person.note && (
          <DetailRow icon={StickyNote} label="Note">
            {person.note}
          </DetailRow>
        )}
      </div>
      <section aria-label={`Events with ${person.name}`} className="space-y-2">
        <div className="flex items-center justify-between gap-2 px-1">
          <h3 className="text-sm font-semibold text-slate-800">
            Appointments, meetings, trips and visits
          </h3>
          <button type="button" className={smallButton} onClick={onAddEvent}>
            <CalendarPlus className="size-3.5" aria-hidden="true" />
            Add event
          </button>
        </div>
        {theirs.length === 0 ? (
          <p className="px-1 text-sm text-slate-500">Nothing planned with {person.name} yet.</p>
        ) : (
          <CircleEventList
            events={theirs}
            people={byPerson}
            today={today}
            skip={person.id}
            onOpen={onOpenEvent}
            label={`Events with ${person.name}`}
          />
        )}
      </section>
      <div className="flex items-center justify-between gap-2 pt-1">
        <EditButton what={person.name} onClick={onEdit} />
        <ConfirmDelete what={person.name} onConfirm={onDelete} />
      </div>
    </div>
  )
}

function CircleNameForm({
  initial = '',
  label,
  onSave,
  onCancel,
}: {
  initial?: string
  label: string
  onSave: (name: string) => Promise<unknown>
  onCancel?: () => void
}) {
  const [name, setName] = useState(initial)
  const [missing, setMissing] = useState(false)
  const { saving, error, run } = useSubmit()
  return (
    <form
      noValidate
      aria-label={label}
      className="grid gap-4"
      onSubmit={async (e) => {
        e.preventDefault()
        setMissing(!name.trim())
        if (name.trim()) await run(() => onSave(name.trim()))
      }}
    >
      <Field label="Circle name" error={missing ? 'Give the circle a name' : undefined}>
        <input
          className={inputClass}
          value={name}
          maxLength={30}
          placeholder="e.g. Neighbours"
          aria-invalid={missing}
          onChange={(e) => setName(e.target.value)}
        />
      </Field>
      <FormActions saving={saving} error={error} onCancel={onCancel} label={label} />
    </form>
  )
}

export default function CirclesPage() {
  const { today } = useToday()
  const query = useCircles()
  const act = useCircleActions()
  const [selected, setSelected] = useState<string[]>([])
  const [filter, setFilter] = useState<string>('all')
  const [search, setSearch] = useState('')
  const [open, setOpen] = useState<Open>(null)
  const [renaming, setRenaming] = useState(false)

  const circles = query.data?.circles ?? []
  const people = query.data?.people ?? []
  const events = query.data?.events ?? [] // missing on a Pi from before events
  const byId = new Map(circles.map((c) => [c.id, c]))
  const byPerson = new Map(people.map((p) => [p.id, p]))
  const loose = people.filter((p) => p.circles.length === 0).length

  const shown = people.filter(
    (p) =>
      (filter === 'all' ||
        (filter === 'none' ? p.circles.length === 0 : p.circles.includes(filter))) &&
      p.name.toLowerCase().includes(search.trim().toLowerCase()),
  )

  const nextBirthday = people
    .map((p) => ({ p, b: p.birthday ? birthdayInfo(p.birthday, today) : null }))
    .filter((x) => x.b)
    .sort((a, b) => a.b!.days - b.b!.days)[0]

  const toggleSelect = (id: string) =>
    setSelected((now) => (now.includes(id) ? now.filter((x) => x !== id) : [...now, id]))

  function addTo(circle: CircleOverview, ids: string[]) {
    const fresh = ids.filter((id) => !byPerson.get(id)?.circles.includes(circle.id))
    if (fresh.length) act.membership.mutate({ ids: fresh, add: circle.id })
    setSelected([])
  }

  function closeSheet() {
    setOpen(null)
    setRenaming(false)
  }

  if (query.isError) {
    const old = /not found/i.test(query.error.message)
    return (
      <main>
        <PageHeader title="Circles" />
        <div className="surface flex flex-col items-center gap-2 rounded-[1.75rem] px-6 py-12 text-center">
          <Users className="size-10 text-slate-300" aria-hidden="true" />
          <p className="font-medium text-slate-800">
            {old ? 'Circles needs the latest Elsa on the Pi' : 'Could not load your circles'}
          </p>
          <p className="max-w-md text-sm text-slate-600">
            {old
              ? 'Pull the latest code on the Pi and restart the backend, then come back.'
              : query.error.message}
          </p>
        </div>
      </main>
    )
  }

  const openPerson = open?.kind === 'person' ? byPerson.get(open.id) : undefined
  const openCircle = open?.kind === 'circle' ? byId.get(open.id) : undefined
  const openEvent =
    open?.kind === 'event' && open.id ? events.find((e) => e.id === open.id) : undefined
  // After saving or closing an event opened from a person, go back to that person.
  const afterEvent = () =>
    open?.kind === 'event' && open.back ? setOpen({ kind: 'person', id: open.back }) : closeSheet()
  const members = openCircle ? people.filter((p) => p.circles.includes(openCircle.id)) : []

  const chip = (active: boolean) =>
    `inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full px-3.5 text-sm font-medium transition ${
      active
        ? 'bg-slate-900 text-white shadow-sm'
        : 'bg-slate-900/[0.04] text-slate-700 hover:bg-slate-900/[0.08]'
    }`

  const coming = events.filter((e) => e.date && e.date >= today).length
  const stats = [
    {
      label: 'People',
      value: people.length,
      icon: Users,
      foot: loose ? `${loose} not in a circle` : 'all in a circle',
    },
    { label: 'Circles', value: circles.length, icon: UsersRound, foot: 'family, friends and more' },
    { label: 'Coming up', value: coming, icon: CalendarHeart, foot: 'plans with your circles' },
    {
      label: 'Next birthday',
      value: nextBirthday ? nextBirthday.p.name.split(' ')[0] : '—',
      icon: Cake,
      foot: nextBirthday ? birthdayWhen(nextBirthday.b!) : 'add birthdays to people',
    },
  ]

  return (
    <main>
      <PageHeader
        title="Circles"
        subtitle={
          query.data ? (
            <>
              {people.length} {people.length === 1 ? 'person' : 'people'} in {circles.length}{' '}
              {circles.length === 1 ? 'circle' : 'circles'}
              {nextBirthday && (
                <>
                  {' · '}
                  {nextBirthday.p.name.split(' ')[0]}:{' '}
                  {birthdayWhen(nextBirthday.b!)
                    .replace(/^Birthday/, 'birthday')
                    .replace(/^Turns/, 'turns')}
                </>
              )}
            </>
          ) : undefined
        }
        tagline={['Family', 'Friends', 'Together']}
        actions={
          <button type="button" className={primaryButton} onClick={() => setOpen({ kind: 'add' })}>
            <UserPlus className="size-4" aria-hidden="true" />
            Add person
          </button>
        }
      />
      {query.data && <StatRow stats={stats} />}

      <div className="flex flex-col gap-6 sm:gap-8">
        <Tile title="People" icon={Users}>
          <div className="mb-4 flex flex-col gap-3 @2xl:flex-row @2xl:items-center">
            <div className="-mx-1 flex min-w-0 flex-1 gap-1.5 overflow-x-auto px-1 pb-1">
              <button
                type="button"
                className={chip(filter === 'all')}
                aria-pressed={filter === 'all'}
                onClick={() => setFilter('all')}
              >
                All <span className="tabular-nums opacity-70">{people.length}</span>
              </button>
              {circles.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  className={chip(filter === c.id)}
                  aria-pressed={filter === c.id}
                  onClick={() => setFilter(c.id)}
                >
                  <span
                    aria-hidden="true"
                    className="size-2 rounded-full"
                    style={{ background: slotColour(c.slot).from }}
                  />
                  {c.name} <span className="tabular-nums opacity-70">{c.count}</span>
                </button>
              ))}
              {loose > 0 && (
                <button
                  type="button"
                  className={chip(filter === 'none')}
                  aria-pressed={filter === 'none'}
                  onClick={() => setFilter('none')}
                >
                  Not in a circle <span className="tabular-nums opacity-70">{loose}</span>
                </button>
              )}
            </div>
            <label className="relative block @2xl:w-56">
              <span className="sr-only">Search people</span>
              <Search
                className="pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                type="search"
                placeholder="Search people"
                className={`${inputClass} min-h-10 py-2 pl-10`}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </label>
          </div>

          {query.isPending && <Empty>Loading…</Empty>}
          {query.data && people.length === 0 && (
            <div className="flex flex-col items-center gap-3 py-8 text-center">
              <Users className="size-10 text-slate-300" aria-hidden="true" />
              <p className="text-sm text-slate-600">Add the important people in your life.</p>
              <button
                type="button"
                className={primaryButton}
                onClick={() => setOpen({ kind: 'add' })}
              >
                <UserPlus className="size-4" aria-hidden="true" />
                Add person
              </button>
            </div>
          )}
          {people.length > 0 && shown.length === 0 && <Empty>Nobody matches.</Empty>}

          <ul
            aria-label="People"
            className="grid grid-cols-1 gap-2.5 @md:grid-cols-2 @3xl:grid-cols-3 @5xl:grid-cols-4"
          >
            {shown.map((p) => {
              const isSelected = selected.includes(p.id)
              return (
                <li
                  key={p.id}
                  draggable
                  onDragStart={(e) => {
                    const ids = isSelected ? selected : [p.id]
                    e.dataTransfer.setData(DRAG_TYPE, JSON.stringify(ids))
                    e.dataTransfer.effectAllowed = 'copy'
                  }}
                  className={`group relative flex items-center rounded-2xl border bg-white/55 transition hover:bg-white/80 ${
                    isSelected
                      ? 'border-sky-500 shadow-[0_0_0_4px] shadow-sky-500/20'
                      : 'border-slate-900/[0.06]'
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setOpen({ kind: 'person', id: p.id })}
                    className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 rounded-2xl py-2.5 pl-2.5 pr-12 text-left"
                  >
                    <Avatar name={p.name} slot={byId.get(p.circles[0])?.slot} />
                    <span className="min-w-0">
                      <span className="block truncate text-[15px] font-semibold text-slate-900">
                        {p.name}
                      </span>
                      <Dots ids={p.circles} byId={byId} />
                    </span>
                  </button>
                  <button
                    type="button"
                    aria-label={`Select ${p.name}`}
                    aria-pressed={isSelected}
                    onClick={() => toggleSelect(p.id)}
                    className={`absolute right-2.5 grid size-8 place-items-center rounded-full border-2 transition ${
                      isSelected
                        ? 'border-sky-600 bg-sky-600 text-white'
                        : 'border-slate-900/15 text-transparent hover:border-sky-500'
                    }`}
                  >
                    <Check className="size-4" aria-hidden="true" />
                  </button>
                </li>
              )
            })}
          </ul>
        </Tile>

        {query.data && (
          <section aria-label="Circles" className="order-first pb-2 md:order-none md:pb-4">
            <p className="on-backdrop-muted mb-5 text-center text-sm">
              {selected.length > 0 ? (
                `Tap a circle to add ${selected.length === 1 ? byPerson.get(selected[0])?.name : `${selected.length} people`}`
              ) : (
                <>
                  <span className="pointer-coarse:hidden">
                    Drag people onto a circle — or select them and tap a circle
                  </span>
                  <span className="hidden pointer-coarse:inline">
                    Tick people, then tap a circle
                  </span>
                </>
              )}
            </p>
            <ul className="flex flex-wrap justify-center gap-x-3 gap-y-5 sm:gap-x-8 sm:gap-y-7">
              {circles.map((c) => (
                <Bubble
                  key={c.id}
                  name={c.name}
                  count={c.count}
                  slot={c.slot}
                  label={
                    selected.length > 0
                      ? `Add ${selected.length} to ${c.name}`
                      : `${c.name}, ${c.count} ${c.count === 1 ? 'person' : 'people'}`
                  }
                  hint={selected.length > 0 ? `+ ${selected.length}` : undefined}
                  onClick={() =>
                    selected.length > 0 ? addTo(c, selected) : setOpen({ kind: 'circle', id: c.id })
                  }
                  onDropPeople={(ids) => addTo(c, ids)}
                />
              ))}
              {circles.length < MAX_CIRCLES && (
                <Bubble
                  dashed
                  name="New circle"
                  label="New circle"
                  onClick={() => setOpen({ kind: 'new', people: selected })}
                  onDropPeople={(ids) => setOpen({ kind: 'new', people: ids })}
                />
              )}
            </ul>
          </section>
        )}

        {query.data && (
          <Tile
            title="Appointments, meetings, trips and visits"
            icon={CalendarHeart}
            badge={
              <button
                type="button"
                className={smallButton}
                onClick={() => setOpen({ kind: 'event', people: selected })}
              >
                <CalendarPlus className="size-3.5" aria-hidden="true" />
                Add event
              </button>
            }
          >
            {events.length === 0 ? (
              <Empty>
                Plan things with your people: a doctor's appointment, a meeting, a trip, a visit.
                Dated ones also show in the calendar and the important dates.
              </Empty>
            ) : (
              <CircleEventList
                events={events}
                people={byPerson}
                today={today}
                onOpen={(e) => setOpen({ kind: 'event', id: e.id })}
              />
            )}
          </Tile>
        )}
      </div>

      {selected.length > 0 && (
        // Floats above the phone nav bar, so the circles are in reach wherever you scrolled.
        <div
          role="region"
          aria-label="Selected people"
          className="fixed bottom-[calc(max(0.75rem,env(safe-area-inset-bottom))+5rem)] left-3 right-20 z-20 flex justify-center md:inset-x-24 md:bottom-6"
          style={{ animation: 'rise 0.2s ease-out both' }}
        >
          <div className="surface-strong flex max-w-full items-center gap-1.5 rounded-[1.5rem] p-1.5 pl-4 text-sm shadow-lg">
            <span className="shrink-0 font-semibold text-slate-800">
              {selected.length} selected
            </span>
            <span className="shrink-0 text-slate-500">· add to</span>
            <div className="flex min-w-0 gap-1 overflow-x-auto">
              {circles.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => addTo(c, selected)}
                  className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full bg-slate-900/[0.05] px-3 font-medium text-slate-800 transition hover:bg-slate-900/10"
                >
                  <span
                    aria-hidden="true"
                    className="size-2 rounded-full"
                    style={{ background: slotColour(c.slot).from }}
                  />
                  {c.name}
                </button>
              ))}
            </div>
            <button
              type="button"
              aria-label="Clear selection"
              onClick={() => setSelected([])}
              className="grid size-9 shrink-0 place-items-center rounded-full text-slate-500 hover:bg-slate-900/5 hover:text-slate-900"
            >
              <X className="size-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}

      <Sheet
        open={open?.kind === 'person' && !!openPerson}
        onClose={closeSheet}
        title={
          open?.kind === 'person' && open.editing
            ? `Edit ${openPerson?.name}`
            : (openPerson?.name ?? '')
        }
      >
        {openPerson &&
          open?.kind === 'person' &&
          (open.editing ? (
            <PersonForm
              circles={circles}
              initial={openPerson}
              today={today}
              onSave={async (body) => {
                await act.updatePerson.mutateAsync({ id: openPerson.id, body })
                setOpen({ kind: 'person', id: openPerson.id })
              }}
              onCancel={() => setOpen({ kind: 'person', id: openPerson.id })}
            />
          ) : (
            <PersonDetails
              person={openPerson}
              byId={byId}
              byPerson={byPerson}
              events={events}
              today={today}
              onOpenEvent={(e) => setOpen({ kind: 'event', id: e.id, back: openPerson.id })}
              onAddEvent={() =>
                setOpen({ kind: 'event', people: [openPerson.id], back: openPerson.id })
              }
              onEdit={() => setOpen({ kind: 'person', id: openPerson.id, editing: true })}
              onDelete={() => {
                act.removePerson.mutate(openPerson.id)
                setSelected((s) => s.filter((x) => x !== openPerson.id))
                closeSheet()
              }}
            />
          ))}
      </Sheet>

      <Sheet open={open?.kind === 'add'} onClose={closeSheet} title="Add person">
        {open?.kind === 'add' && (
          <PersonForm
            circles={circles}
            defaultCircles={open.circles}
            today={today}
            onSave={async (body) => {
              await act.addPerson.mutateAsync(body)
              closeSheet()
            }}
            onCancel={closeSheet}
          />
        )}
      </Sheet>

      <Sheet
        open={open?.kind === 'event' && (!open.id || !!openEvent)}
        onClose={afterEvent}
        title={openEvent ? `Edit ${eventTitle(openEvent)}` : 'Add event'}
      >
        {open?.kind === 'event' && (
          <CircleEventForm
            key={open.id ?? 'new'}
            people={people}
            initial={openEvent}
            defaultPeople={open.people}
            onSave={async (body) => {
              if (openEvent) await act.updateEvent.mutateAsync({ id: openEvent.id, body })
              else await act.addEvent.mutateAsync(body)
              if (!open.back) setSelected([])
              afterEvent()
            }}
            onCancel={afterEvent}
            onDelete={
              openEvent
                ? () => {
                    act.removeEvent.mutate(openEvent.id)
                    afterEvent()
                  }
                : undefined
            }
          />
        )}
      </Sheet>

      <Sheet open={open?.kind === 'new'} onClose={closeSheet} title="New circle">
        {open?.kind === 'new' && (
          <>
            {open.people.length > 0 && (
              <p className="mb-4 text-sm text-slate-600">
                {open.people
                  .map((id) => byPerson.get(id)?.name)
                  .filter(Boolean)
                  .join(', ')}{' '}
                will be added to it.
              </p>
            )}
            <CircleNameForm
              label="Create circle"
              onSave={async (name) => {
                const made = await act.addCircle.mutateAsync(name)
                if (open.people.length) {
                  await act.membership.mutateAsync({ ids: open.people, add: made.id })
                }
                setSelected([])
                closeSheet()
              }}
              onCancel={closeSheet}
            />
          </>
        )}
      </Sheet>

      <Sheet open={!!openCircle} onClose={closeSheet} title={openCircle?.name ?? ''}>
        {openCircle && (
          <div className="space-y-5">
            {renaming ? (
              <CircleNameForm
                initial={openCircle.name}
                label="Rename"
                onSave={async (name) => {
                  await act.renameCircle.mutateAsync({ id: openCircle.id, name })
                  setRenaming(false)
                }}
                onCancel={() => setRenaming(false)}
              />
            ) : (
              <>
                {members.length === 0 ? (
                  <Empty>Nobody in this circle yet.</Empty>
                ) : (
                  <ul aria-label={`People in ${openCircle.name}`} className="space-y-1.5">
                    {members.map((p) => {
                      const b = p.birthday ? birthdayInfo(p.birthday, today) : null
                      return (
                        <li
                          key={p.id}
                          className="flex items-center gap-1 rounded-2xl bg-slate-900/[0.03] pr-2"
                        >
                          <button
                            type="button"
                            onClick={() => setOpen({ kind: 'person', id: p.id })}
                            className="flex min-w-0 flex-1 items-center gap-3 rounded-2xl p-2.5 text-left hover:bg-slate-900/[0.03]"
                          >
                            <Avatar name={p.name} slot={openCircle.slot} />
                            <span className="min-w-0">
                              <span className="block truncate font-semibold text-slate-900">
                                {p.name}
                              </span>
                              <span className="block truncate text-xs text-slate-600">
                                {[b && birthdayWhen(b), p.phone].filter(Boolean).join(' · ') ||
                                  'No details yet'}
                              </span>
                            </span>
                          </button>
                          <button
                            type="button"
                            aria-label={`Remove ${p.name} from ${openCircle.name}`}
                            onClick={() =>
                              act.membership.mutate({ ids: [p.id], remove: openCircle.id })
                            }
                            className="grid size-9 shrink-0 place-items-center rounded-full text-slate-500 hover:bg-rose-50 hover:text-rose-700"
                          >
                            <X className="size-4" aria-hidden="true" />
                          </button>
                        </li>
                      )
                    })}
                  </ul>
                )}
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-900/[0.06] pt-4">
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      className={primaryButton}
                      onClick={() => setOpen({ kind: 'add', circles: [openCircle.id] })}
                    >
                      <UserPlus className="size-4" aria-hidden="true" />
                      Add person
                    </button>
                    <button type="button" className={quietButton} onClick={() => setRenaming(true)}>
                      Rename
                    </button>
                  </div>
                  <ConfirmDelete
                    what={`circle ${openCircle.name}`}
                    onConfirm={() => {
                      act.removeCircle.mutate(openCircle.id)
                      if (filter === openCircle.id) setFilter('all')
                      closeSheet()
                    }}
                  />
                </div>
              </>
            )}
          </div>
        )}
      </Sheet>
      <Motto icon={Heart}>Stay close to the people who matter.</Motto>
    </main>
  )
}
