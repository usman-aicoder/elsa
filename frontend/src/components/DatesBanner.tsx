import { Cake, CalendarHeart, Heart, X } from 'lucide-react'
import { useState } from 'react'
import type { UpcomingDate } from '../api/client'
import { categoryIcon, joinNames } from '../circles'
import { dateWhen as when } from '../format'
import DatesTile from './DatesTile'
import Sheet from './ui/Sheet'

const HIDDEN = 'elsa-hidden-dates'

const keyOf = (d: UpcomingDate) => `${d.date}|${d.label}`

function readHidden(): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(HIDDEN) ?? '[]')
    return Array.isArray(v) ? v : []
  } catch {
    return []
  }
}

function iconFor(d: UpcomingDate) {
  if (d.category) return categoryIcon(d.category) // an appointment, trip or visit from Circles
  const l = d.label.toLowerCase()
  if (l.includes('birthday')) return Cake
  if (l.includes('anniversary') || l.includes('wedding')) return Heart
  return CalendarHeart
}

function age(d: UpcomingDate): string | null {
  if (d.turns == null) return null
  return d.label.toLowerCase().includes('birthday') ? `Turns ${d.turns}` : `${d.turns} years`
}

type Props = { dates: UpcomingDate[]; days: number }

/**
 * A banner for the nearest important date within `days` (0 = never). "Hide" hides that
 * date until it comes round again; "+n more" lists the rest in a popup.
 */
export default function DatesBanner({ dates, days }: Props) {
  const [hidden, setHidden] = useState(readHidden)
  const [open, setOpen] = useState(false)
  const due = dates.filter((d) => d.days < days && !hidden.includes(keyOf(d)))
  if (due.length === 0) return null
  const d = due[0]
  const Icon = iconFor(d)
  const today = d.days === 0

  function hide() {
    // Keep only keys for dates still ahead, so the list does not grow forever
    const ahead = new Set(dates.map(keyOf))
    const next = [...hidden.filter((k) => ahead.has(k)), keyOf(d)]
    localStorage.setItem(HIDDEN, JSON.stringify(next))
    setHidden(next)
  }

  return (
    <section
      aria-label="Important date"
      className="surface relative overflow-hidden rounded-[1.75rem]"
      style={{ animation: 'rise 0.5s ease-out both' }}
    >
      <div
        aria-hidden="true"
        className={`absolute inset-0 bg-gradient-to-r ${
          today
            ? 'from-amber-300/35 via-rose-300/20 to-sky-300/20'
            : 'from-sky-400/20 via-sky-300/10 to-transparent'
        }`}
      />
      <div className="relative flex items-center gap-4 p-4 sm:px-6">
        <span
          className={`grid size-12 shrink-0 place-items-center rounded-2xl ${
            today ? 'bg-amber-500 text-white' : 'bg-sky-600 text-white'
          }`}
        >
          <Icon className="size-6" aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-600">
            {when(d)}
          </p>
          <p className="truncate text-lg font-semibold tracking-tight text-slate-900">
            {d.label}
            {today && ' 🎉'}
          </p>
          {age(d) && <p className="text-sm text-slate-600">{age(d)}</p>}
          {(d.people?.length ?? 0) > 0 && (
            <p className="truncate text-sm text-slate-600">With {joinNames(d.people)}</p>
          )}
        </div>
        {due.length > 1 && (
          <button
            type="button"
            onClick={() => setOpen(true)}
            className="shrink-0 rounded-full bg-slate-900/5 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-900/10"
          >
            +{due.length - 1} more
          </button>
        )}
        <button
          type="button"
          onClick={hide}
          aria-label={`Hide ${d.label} until next time`}
          className="grid size-9 shrink-0 place-items-center rounded-full text-slate-500 hover:bg-slate-900/5 hover:text-slate-900"
        >
          <X className="size-4" aria-hidden="true" />
        </button>
      </div>
      <Sheet open={open} onClose={() => setOpen(false)} title="Coming up">
        <DatesTile dates={dates} />
      </Sheet>
    </section>
  )
}
