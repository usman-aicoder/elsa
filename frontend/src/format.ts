import type { Reminder } from './api/client'
import { format, parseISO } from 'date-fns'

/** "09:00:00" -> "09:00" */
export function hhmm(time: string | null | undefined): string {
  return time ? time.slice(0, 5) : ''
}

/** "2026-10-30" -> "Fri 30 Oct" */
export function shortDate(isoDate: string): string {
  return format(parseISO(isoDate), 'EEE d MMM')
}

/** "2026-10-30" -> "Friday 30 October" */
export function longDate(isoDate: string): string {
  return format(parseISO(isoDate), 'EEEE d MMMM')
}

/** "2544.80", "SEK" -> "2,544.80 kr" */
export function money(amount: string, currency: string): string {
  const n = Number(amount)
  const text = n.toLocaleString('en-GB', {
    minimumFractionDigits: Number.isInteger(n) ? 0 : 2,
    maximumFractionDigits: 2,
  })
  return currency === 'SEK' ? `${text} kr` : `${text} ${currency}`
}

export function eventTime(e: { all_day: boolean; start?: string | null; end?: string | null }) {
  if (e.all_day) return 'All day'
  return e.end ? `${hhmm(e.start)}–${hhmm(e.end)}` : hhmm(e.start)
}

export const WEEKDAYS = [
  'Monday',
  'Tuesday',
  'Wednesday',
  'Thursday',
  'Friday',
  'Saturday',
  'Sunday',
]

/** "Every Monday at 07:30", "Fri 30 Oct at 18:00" */
export function schedule(r: Reminder): string {
  const at = r.time ? ` at ${hhmm(r.time)}` : ''
  if (r.kind === 'daily') return `Every day${at}`
  if (r.kind === 'weekly') return `Every ${WEEKDAYS[r.weekday ?? 0]}${at}`
  return `${r.date ? shortDate(r.date) : ''}${at}`
}

/** "Today", "Tomorrow", "In 5 days · Wednesday 4 November" */
export function dateWhen(d: { days: number; date: string }): string {
  if (d.days === 0) return 'Today'
  if (d.days === 1) return 'Tomorrow'
  return `In ${d.days} days · ${format(parseISO(d.date), 'EEEE d MMMM')}`
}
