import { addDays, getISOWeek, parseISO } from 'date-fns'
import { CalendarDays } from 'lucide-react'
import type { DayEvents } from '../api/client'
import { eventTime, shortDate } from '../format'
import Tile, { Empty } from './Tile'

type Props = { week: DayEvents[]; today: string }

export default function WeekTile({ week, today }: Props) {
  const anyEvents = week.some((d) => d.events.length > 0)
  // ISO week number of the week shown (its 4th day is the Thursday for a Monday start)
  const middle = week.length ? addDays(parseISO(week[0].date), 3) : parseISO(today)
  return (
    <Tile title={`Week ${getISOWeek(middle)}`} icon={CalendarDays}>
      {!anyEvents && <Empty>No events this week</Empty>}
      <ol className="grid grid-cols-1 gap-2 md:grid-cols-7">
        {week.map((day) => {
          const isToday = day.date === today
          return (
            <li
              key={day.date}
              aria-current={isToday ? 'date' : undefined}
              className={`rounded-lg p-2 ${isToday ? 'bg-sky-50 ring-1 ring-sky-300' : 'bg-slate-50'}`}
            >
              <p className={`text-sm font-medium ${isToday ? 'text-sky-800' : 'text-slate-600'}`}>
                {shortDate(day.date)}
              </p>
              <ul className="mt-1 space-y-1 text-sm">
                {day.events.map((e) => (
                  <li key={e.id}>
                    <span className="text-xs tabular-nums text-slate-500">{eventTime(e)}</span>
                    <p>{e.title}</p>
                    {e.place && <p className="text-xs text-slate-500">{e.place}</p>}
                  </li>
                ))}
              </ul>
            </li>
          )
        })}
      </ol>
    </Tile>
  )
}
