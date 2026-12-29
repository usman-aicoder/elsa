import { MapPin } from 'lucide-react'
import { useState } from 'react'
import type { CircleEvent, Person } from '../api/client'
import {
  categoryIcon,
  categoryLabel,
  eventTitle,
  eventWhen,
  joinNames,
  sortEvents,
} from '../circles'

function EventRow({
  event,
  names,
  past,
  onOpen,
}: {
  event: CircleEvent
  names: string[]
  past?: boolean
  onOpen: (e: CircleEvent) => void
}) {
  const Icon = categoryIcon(event.category)
  const title = eventTitle(event)
  return (
    <li>
      <button
        type="button"
        onClick={() => onOpen(event)}
        aria-label={`${title}, ${eventWhen(event)}`}
        className={`flex w-full items-start gap-3 rounded-2xl border border-slate-900/[0.06] bg-white/55 px-3 py-2.5 text-left transition hover:bg-white/80 ${
          past ? 'opacity-70' : ''
        }`}
      >
        <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-sky-500/10 text-sky-700">
          <Icon className="size-4" aria-hidden="true" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-[15px] font-semibold leading-snug text-slate-900">
            {title}
            {event.title && event.category && (
              <span className="ml-1.5 text-xs font-medium text-slate-500">
                {categoryLabel(event.category)}
              </span>
            )}
          </span>
          <span className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-slate-600">
            <span className={event.date ? 'tabular-nums' : 'italic'}>{eventWhen(event)}</span>
            {event.place && (
              <span className="inline-flex items-center gap-1">
                <MapPin className="size-3" aria-hidden="true" />
                {event.place}
              </span>
            )}
          </span>
          {names.length > 0 && (
            <span className="mt-0.5 block text-xs text-slate-600">With {joinNames(names)}</span>
          )}
          {event.note && (
            <span className="mt-1 block truncate text-xs text-slate-500">{event.note}</span>
          )}
        </span>
      </button>
    </li>
  )
}

/**
 * Appointments, meetings, trips and visits: coming up, then the ones without a date yet,
 * then the past ones behind a button. `skip` leaves a person out of the "With …" line
 * (on their own page it goes without saying).
 */
export default function CircleEventList({
  events,
  people,
  today,
  skip,
  onOpen,
  label = 'Events',
}: {
  events: CircleEvent[]
  people: Map<string, Person>
  today: string
  skip?: string
  onOpen: (e: CircleEvent) => void
  label?: string
}) {
  const [showPast, setShowPast] = useState(false)
  const { upcoming, undated, past } = sortEvents(events, today)
  const names = (e: CircleEvent) =>
    e.people
      .filter((id) => id !== skip)
      .map((id) => people.get(id)?.name)
      .filter((n): n is string => !!n)
  const row = (e: CircleEvent, isPast = false) => (
    <EventRow key={e.id} event={e} names={names(e)} past={isPast} onOpen={onOpen} />
  )
  return (
    <div className="space-y-3">
      {upcoming.length + undated.length > 0 && (
        <ul aria-label={label} className="space-y-2">
          {upcoming.map((e) => row(e))}
          {undated.map((e) => row(e))}
        </ul>
      )}
      {past.length > 0 && (
        <>
          <button
            type="button"
            aria-expanded={showPast}
            onClick={() => setShowPast(!showPast)}
            className="px-1 text-sm font-medium text-sky-700 hover:underline"
          >
            {showPast ? 'Hide past events' : `Past events (${past.length})`}
          </button>
          {showPast && (
            <ul aria-label={`Past ${label.toLowerCase()}`} className="space-y-2">
              {past.map((e) => row(e, true))}
            </ul>
          )}
        </>
      )}
    </div>
  )
}
