import { Gift } from 'lucide-react'
import { Link } from 'react-router'
import type { UpcomingDate } from '../api/client'
import { joinNames } from '../circles'
import { shortDate } from '../format'
import Tile, { Empty } from './Tile'

function when(days: number): string {
  if (days === 0) return 'Today'
  if (days === 1) return 'Tomorrow'
  return `In ${days} days`
}

/** Birthdays, important dates from onboarding and events from Circles, next 60 days. */
export default function DatesTile({ dates }: { dates: UpcomingDate[] }) {
  return (
    <Tile title="Important dates" icon={Gift}>
      {dates.length === 0 ? (
        <Empty>
          Nothing in the next 60 days.{' '}
          <Link to="/welcome" className="text-sky-700 underline">
            Add dates
          </Link>{' '}
          or{' '}
          <Link to="/circles" className="text-sky-700 underline">
            plan something with your people
          </Link>
        </Empty>
      ) : (
        <ul className="space-y-2 text-sm">
          {dates.map((d) => (
            <li
              key={`${d.label}-${d.date}`}
              className={`flex items-baseline justify-between gap-3 rounded-lg px-2 py-1 ${
                d.days === 0 ? 'bg-amber-50 font-medium' : ''
              }`}
            >
              <span className="min-w-0">
                {d.label}
                {d.turns != null && <span className="text-slate-500"> · {d.turns} years</span>}
                {(d.people?.length ?? 0) > 0 && (
                  <span className="text-slate-500"> · with {joinNames(d.people, 2)}</span>
                )}
              </span>
              <span className="shrink-0 text-right text-slate-600">
                {d.days === 0 && <span aria-hidden="true">🎉 </span>}
                {when(d.days)}
                {d.days > 1 && <span className="text-slate-400"> · {shortDate(d.date)}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Tile>
  )
}
