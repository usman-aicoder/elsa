import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { differenceInCalendarDays, format, parseISO } from 'date-fns'
import {
  BriefcaseBusiness,
  CalendarDays,
  House,
  Plane,
  Stethoscope,
  type LucideIcon,
} from 'lucide-react'
import {
  del,
  getJson,
  postJson,
  putJson,
  type Circle,
  type CircleEvent,
  type CircleEventIn,
  type CirclesOut,
  type EventCategory,
  type Person,
  type PersonIn,
} from './api/client'

export const MAX_CIRCLES = 5

/**
 * One fixed colour per slot (1-5). A circle keeps its slot for life, so removing one never
 * repaints the others. Literal colours: they must look the same in light and dark mode.
 * The circle's name is always written next to its colour.
 */
export const SLOT_COLOURS: Record<number, { from: string; to: string }> = {
  1: { from: '#3b7be0', to: '#1f4fa6' },
  2: { from: '#e45c72', to: '#a92d47' },
  3: { from: '#d4860f', to: '#8d4c05' },
  4: { from: '#22a07a', to: '#106a4c' },
  5: { from: '#8460dc', to: '#5332a6' },
}

export const slotColour = (slot: number | undefined) =>
  slot ? SLOT_COLOURS[slot] : { from: '#94a3b8', to: '#475569' }

export const slotGradient = (slot: number | undefined) => {
  const c = slotColour(slot)
  return `linear-gradient(145deg, ${c.from}, ${c.to})`
}

export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean)
  const letters = words.length > 1 ? [words[0], words[words.length - 1]] : words
  return letters.map((w) => [...w][0]?.toUpperCase() ?? '').join('') || '?'
}

/** Keep +, digits and nothing else: what a phone needs to dial. */
export const telHref = (phone: string) => `tel:${phone.replace(/[^\d+]/g, '')}`
export const smsHref = (phone: string) => `sms:${phone.replace(/[^\d+]/g, '')}`

export type BirthdayInfo = { label: string; days: number; turns: number | null }

/** "12 May 1990" / "28 May", and how far away the next one is. */
export function birthdayInfo(birthday: string, today: string): BirthdayInfo | null {
  const m = /^(?:(\d{4})-)?(\d{2})-(\d{2})$/.exec(birthday)
  if (!m) return null
  const year = m[1] ? Number(m[1]) : null
  const month = Number(m[2])
  const day = Number(m[3])
  const now = parseISO(today)
  const on = (y: number) => {
    // 29 Feb in a normal year: celebrate on the 28th
    const d = new Date(y, month - 1, day)
    return d.getMonth() === month - 1 ? d : new Date(y, 1, 28)
  }
  let next = on(now.getFullYear())
  if (differenceInCalendarDays(next, now) < 0) next = on(now.getFullYear() + 1)
  const label = format(new Date(year ?? 2000, month - 1, day), year ? 'd MMMM yyyy' : 'd MMMM')
  return {
    label,
    days: differenceInCalendarDays(next, now),
    turns: year && next.getFullYear() > year ? next.getFullYear() - year : null,
  }
}

export function birthdayWhen(info: BirthdayInfo): string {
  const when = info.days === 0 ? 'today' : info.days === 1 ? 'tomorrow' : `in ${info.days} days`
  return info.turns ? `Turns ${info.turns} ${when}` : `Birthday ${when}`
}

// --- events: appointments, meetings, trips and visits with my people ---------------------

export const CATEGORIES: { value: Exclude<EventCategory, ''>; label: string }[] = [
  { value: 'appointment', label: 'Appointment' },
  { value: 'meeting', label: 'Meeting' },
  { value: 'travel', label: 'Travel' },
  { value: 'visit', label: 'Visit' },
  { value: 'other', label: 'Other' },
]

export const CATEGORY_ICONS: Record<string, LucideIcon> = {
  appointment: Stethoscope,
  meeting: BriefcaseBusiness,
  travel: Plane,
  visit: House,
}

export const categoryIcon = (c: string | undefined) => CATEGORY_ICONS[c ?? ''] ?? CalendarDays

/** "Sara, Omar and 2 more" */
export function joinNames(names: string[], max = 3): string {
  if (names.length <= max) return names.join(', ')
  return `${names.slice(0, max).join(', ')} and ${names.length - max} more`
}

export const categoryLabel = (c: string | undefined) =>
  CATEGORIES.find((x) => x.value === c)?.label ?? ''

/** What to call an event that may have no title (the Pi uses the same rule). */
export function eventTitle(e: Pick<CircleEvent, 'title' | 'category'>): string {
  if (e.title) return e.title
  return e.category && e.category !== 'other' ? categoryLabel(e.category) : 'Event'
}

/** "Sat 20 Dec · 14:30", or "No date yet". */
export function eventWhen(e: Pick<CircleEvent, 'date' | 'time'>): string {
  if (!e.date) return 'No date yet'
  const day = format(parseISO(e.date), 'EEE d MMM yyyy')
  return e.time ? `${day} · ${e.time.slice(0, 5)}` : day
}

/** Coming up first (soonest first), then the ones without a date, then the past (latest first). */
export function sortEvents<T extends Pick<CircleEvent, 'date' | 'time'>>(
  events: T[],
  today: string,
): { upcoming: T[]; undated: T[]; past: T[] } {
  const key = (e: T) => `${e.date}T${e.time ?? ''}`
  const dated = events.filter((e) => e.date).sort((a, b) => key(a).localeCompare(key(b)))
  return {
    upcoming: dated.filter((e) => e.date! >= today),
    undated: events.filter((e) => !e.date),
    past: dated.filter((e) => e.date! < today).reverse(),
  }
}

// --- data ------------------------------------------------------------------------------

export const useCircles = (enabled = true) =>
  useQuery({
    queryKey: ['circles'],
    enabled,
    queryFn: () => getJson<CirclesOut>('/api/circles'),
    retry: (count, error) => !/not found/i.test(error.message) && count < 2,
  })

export function useCircleActions() {
  const qc = useQueryClient()
  const onSuccess = () => {
    qc.invalidateQueries({ queryKey: ['circles'] })
    qc.invalidateQueries({ queryKey: ['dashboard'] }) // birthdays and events in the dates banner
    qc.invalidateQueries({ queryKey: ['calendar'] }) // dated events show in the calendar too
  }
  return {
    addCircle: useMutation({
      mutationFn: (name: string) => postJson<Circle>('/api/circles', { name }),
      onSuccess,
    }),
    renameCircle: useMutation({
      mutationFn: ({ id, name }: { id: string; name: string }) =>
        putJson<Circle>(`/api/circles/${id}`, { name }),
      onSuccess,
    }),
    removeCircle: useMutation({
      mutationFn: (id: string) => del(`/api/circles/${id}`),
      onSuccess,
    }),
    addPerson: useMutation({
      mutationFn: (body: PersonIn) => postJson<Person>('/api/people', body),
      onSuccess,
    }),
    updatePerson: useMutation({
      mutationFn: ({ id, body }: { id: string; body: PersonIn }) =>
        putJson<Person>(`/api/people/${id}`, body),
      onSuccess,
    }),
    removePerson: useMutation({
      mutationFn: (id: string) => del(`/api/people/${id}`),
      onSuccess,
    }),
    addEvent: useMutation({
      mutationFn: (body: CircleEventIn) => postJson<CircleEvent>('/api/circles/events', body),
      onSuccess,
    }),
    updateEvent: useMutation({
      mutationFn: ({ id, body }: { id: string; body: CircleEventIn }) =>
        putJson<CircleEvent>(`/api/circles/events/${id}`, body),
      onSuccess,
    }),
    removeEvent: useMutation({
      mutationFn: (id: string) => del(`/api/circles/events/${id}`),
      onSuccess,
    }),
    /** Several people into (or out of) one circle, e.g. after a drop or a tap. */
    membership: useMutation({
      mutationFn: ({ ids, add, remove }: { ids: string[]; add?: string; remove?: string }) =>
        Promise.all(ids.map((id) => putJson<Person>(`/api/people/${id}/circles`, { add, remove }))),
      onSuccess,
    }),
  }
}
