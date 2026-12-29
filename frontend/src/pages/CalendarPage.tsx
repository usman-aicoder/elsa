import { format, parseISO } from 'date-fns'
import {
  CalendarCheck,
  Cake,
  CalendarPlus,
  CalendarRange,
  CloudDownload,
  Flame,
  Gift,
  MapPin,
  Sparkles,
  Users,
} from 'lucide-react'
import { useState } from 'react'
import type { CalendarEvent, EventIn, Occasion } from '../api/client'
import { categoryLabel, joinNames, useCircleActions, useCircles } from '../circles'
import MonthPicker from '../components/MonthPicker'
import PageHeader from '../components/PageHeader'
import Tile, { Empty } from '../components/Tile'
import { Motto, StatRow } from '../components/ui/StatTile'
import CircleEventForm from '../forms/CircleEventForm'
import EventForm from '../forms/EventForm'
import { ConfirmDelete, EditButton } from '../forms/FormParts'
import { eventTime } from '../format'
import { useCrud, useEvents, useOccasions } from '../hooks/useData'
import { useToday } from '../hooks/useToday'
import { monthRange } from '../months'

/** A birthday or important date: shown on its day, changed in Circles or Settings. */
function OccasionRow({ o }: { o: Occasion }) {
  const Icon = o.kind === 'birthday' ? Cake : Gift
  return (
    <li className="relative flex items-center gap-3 rounded-2xl border border-slate-900/[0.06] bg-white/50 py-3 pl-4 pr-3">
      <span aria-hidden="true" className="absolute inset-y-3 left-0 w-1 rounded-full bg-rose-400" />
      <Icon className="size-4 shrink-0 text-rose-600" aria-hidden="true" />
      <p className="min-w-0 flex-1 text-[15px] font-semibold leading-snug text-slate-900">
        {o.label}
        {o.turns ? (
          <span className="ml-1.5 text-xs font-medium text-rose-700">
            {o.kind === 'birthday' ? `turns ${o.turns}` : `${o.turns} years`}
          </span>
        ) : null}
      </p>
    </li>
  )
}

/** A small calendar leaf: weekday over a big day number. */
function DateBadge({ date, today }: { date: string; today: boolean }) {
  const d = parseISO(date)
  return (
    <div
      className={`flex w-14 shrink-0 flex-col items-center rounded-2xl py-2 ${
        today
          ? 'bg-sky-700 text-white shadow-[0_6px_16px_-6px] shadow-sky-700/50'
          : 'bg-slate-900/[0.04] text-slate-900'
      }`}
    >
      <span
        className={`text-[11px] font-semibold uppercase tracking-[0.12em] ${today ? '' : 'text-slate-500'}`}
      >
        {format(d, 'EEE')}
      </span>
      <span className="figure text-2xl font-semibold leading-tight">{format(d, 'd')}</span>
    </div>
  )
}

export default function CalendarPage() {
  const { today } = useToday()
  const [month, setMonth] = useState(today.slice(0, 7))
  const { from, to } = monthRange(month)
  const events = useEvents(from, to)
  const occasions = useOccasions(from, to)
  const crud = useCrud<EventIn, CalendarEvent>('calendar', '/api/calendar/events')
  const [editing, setEditing] = useState<string>()
  // Events made in Circles show here too; they are edited with the Circles form.
  const fromCircles = (e: CalendarEvent) => e.source === 'circles'
  // Google events are a read-only copy: change them in Google Calendar.
  const fromGoogle = (e: CalendarEvent) => e.source === 'google'
  // Reminders show here too (they are edited on the Reminders page).
  const fromReminder = (e: CalendarEvent) => e.source === 'reminder'
  const circles = useCircles((events.data ?? []).some(fromCircles))
  const circleActions = useCircleActions()

  const byDate = new Map<string, CalendarEvent[]>()
  for (const e of events.data ?? []) byDate.set(e.date, [...(byDate.get(e.date) ?? []), e])
  const datesOn = new Map<string, Occasion[]>()
  for (const o of occasions.data ?? []) datesOn.set(o.date, [...(datesOn.get(o.date) ?? []), o])
  const days = [...new Set([...byDate.keys(), ...datesOn.keys()])].sort()
  const count = events.data?.length ?? 0
  const special = occasions.data?.length ?? 0
  const all = events.data ?? []
  const next = all
    .filter((e) => e.date >= today && e.source !== 'reminder')
    .sort((a, b) => (a.date + (a.start ?? '')).localeCompare(b.date + (b.start ?? '')))[0]
  const busiest = [...byDate.entries()].sort((a, b) => b[1].length - a[1].length)[0]
  const google = all.filter(fromGoogle).length
  const stats = [
    {
      label: `In ${format(parseISO(`${month}-01`), 'MMMM')}`,
      value: count,
      unit: count === 1 ? 'event' : 'events',
      icon: CalendarRange,
      foot: special
        ? `and ${special} special ${special === 1 ? 'day' : 'days'}`
        : 'no special days',
    },
    {
      label: 'Next up',
      value: next ? format(parseISO(next.date), 'EEE d') : '—',
      icon: CalendarCheck,
      foot: next
        ? `${next.title}${next.start ? ` · ${next.start.slice(0, 5)}` : ''}`
        : 'nothing planned',
    },
    {
      label: 'Busiest day',
      value: busiest ? format(parseISO(busiest[0]), 'EEE d') : '—',
      icon: Flame,
      foot: busiest
        ? `${busiest[1].length} ${busiest[1].length === 1 ? 'thing' : 'things'} that day`
        : 'a quiet month',
    },
    {
      label: 'From Google',
      value: google,
      icon: CloudDownload,
      foot: google ? 'copies, changed in Google' : 'none this month',
    },
  ]

  return (
    <main>
      <PageHeader
        title="Calendar"
        subtitle={
          events.data
            ? `${count === 0 ? 'Nothing planned' : `${count} ${count === 1 ? 'event' : 'events'}`}${
                special ? ` and ${special} ${special === 1 ? 'special day' : 'special days'}` : ''
              } in ${format(parseISO(`${month}-01`), 'MMMM')}`
            : undefined
        }
        tagline={['Plan', 'Meet', 'Remember']}
        actions={<MonthPicker month={month} onChange={setMonth} />}
      />
      {events.data && <StatRow stats={stats} />}
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)] sm:gap-6">
        <Tile title="Add event" icon={CalendarPlus} className="lg:sticky lg:top-16">
          <EventForm defaultDate={today} onSave={(body) => crud.create.mutateAsync(body)} />
        </Tile>
        <Tile title="Events" icon={CalendarRange}>
          {events.isPending && <Empty>Loading…</Empty>}
          {events.isError && <Empty>Could not load events.</Empty>}
          {events.data?.length === 0 && special === 0 && (
            <div className="flex flex-col items-center gap-2 py-10 text-center">
              <CalendarRange className="size-10 text-slate-300" aria-hidden="true" />
              <p className="text-sm text-slate-600">No events this month</p>
            </div>
          )}
          <div className="space-y-5">
            {days.map((date) => (
              <section
                key={date}
                aria-label={format(parseISO(date), 'EEEE d MMMM')}
                className="flex gap-4"
              >
                <DateBadge date={date} today={date === today} />
                <ul className="min-w-0 flex-1 space-y-2">
                  {(datesOn.get(date) ?? []).map((o) => (
                    <OccasionRow key={`${o.kind}-${o.label}`} o={o} />
                  ))}
                  {(byDate.get(date) ?? []).map((e) =>
                    editing === e.id && fromCircles(e) ? (
                      <li key={e.id} className="rounded-2xl bg-slate-900/[0.03] p-3">
                        {circles.data ? (
                          <CircleEventForm
                            people={circles.data.people}
                            initial={circles.data.events?.find((x) => x.id === e.id)}
                            onSave={async (body) => {
                              await circleActions.updateEvent.mutateAsync({ id: e.id, body })
                              setEditing(undefined)
                            }}
                            onCancel={() => setEditing(undefined)}
                          />
                        ) : (
                          <Empty>Loading…</Empty>
                        )}
                      </li>
                    ) : editing === e.id ? (
                      <li key={e.id} className="rounded-2xl bg-slate-900/[0.03] p-3">
                        <EventForm
                          initial={e}
                          defaultDate={e.date}
                          onSave={async (body) => {
                            await crud.update.mutateAsync({ id: e.id, body })
                            setEditing(undefined)
                          }}
                          onCancel={() => setEditing(undefined)}
                        />
                      </li>
                    ) : (
                      <li
                        key={e.id}
                        className="group relative flex items-start gap-3 rounded-2xl border border-slate-900/[0.06] bg-white/50 py-3 pl-4 pr-2 transition hover:bg-white/80"
                      >
                        <span
                          aria-hidden="true"
                          className={`absolute inset-y-3 left-0 w-1 rounded-full ${
                            fromCircles(e)
                              ? 'bg-violet-500'
                              : fromGoogle(e)
                                ? 'bg-emerald-500'
                                : fromReminder(e)
                                  ? 'bg-amber-500'
                                  : 'bg-sky-500'
                          }`}
                        />
                        <div className="min-w-0 flex-1">
                          <p className="text-[15px] font-semibold leading-snug text-slate-900">
                            {e.title}
                            {fromGoogle(e) && (
                              <span className="ml-1.5 text-xs font-medium text-emerald-700">
                                Google
                              </span>
                            )}
                            {fromReminder(e) && (
                              <span className="ml-1.5 text-xs font-medium text-amber-700">
                                Reminder
                              </span>
                            )}
                            {fromCircles(e) && categoryLabel(e.category) && (
                              <span className="ml-1.5 text-xs font-medium text-violet-700">
                                {categoryLabel(e.category)}
                              </span>
                            )}
                          </p>
                          <p className="mt-0.5 flex flex-wrap items-center gap-x-3 text-xs text-slate-600">
                            <span className="tabular-nums">{eventTime(e)}</span>
                            {e.place && (
                              <span className="inline-flex items-center gap-1">
                                <MapPin className="size-3" aria-hidden="true" />
                                {e.place}
                              </span>
                            )}
                            {(e.people?.length ?? 0) > 0 && (
                              <span className="inline-flex items-center gap-1">
                                <Users className="size-3" aria-hidden="true" />
                                With {joinNames(e.people)}
                              </span>
                            )}
                          </p>
                          {e.note && <p className="mt-1 text-xs text-slate-500">{e.note}</p>}
                        </div>
                        {!fromGoogle(e) && !fromReminder(e) && (
                          <span className="flex shrink-0">
                            <EditButton what={e.title} onClick={() => setEditing(e.id)} />
                            <ConfirmDelete
                              what={e.title}
                              onConfirm={() =>
                                fromCircles(e)
                                  ? circleActions.removeEvent.mutate(e.id)
                                  : crud.remove.mutate(e.id)
                              }
                            />
                          </span>
                        )}
                      </li>
                    ),
                  )}
                </ul>
              </section>
            ))}
          </div>
        </Tile>
      </div>
      <Motto icon={Sparkles}>Plan the week, enjoy the days.</Motto>
    </main>
  )
}
