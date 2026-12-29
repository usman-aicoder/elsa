import { BellRing } from 'lucide-react'
import type { TodayReminder } from '../api/client'
import { hhmm, shortDate } from '../format'
import Tile, { Empty } from './Tile'

type Props = {
  reminders: TodayReminder[] // the next 24 hours
  today: string
  onToggle?: (id: string, done: boolean) => void
}

export default function RemindersTile({ reminders, today, onToggle }: Props) {
  const open = reminders.filter((r) => !r.done).length
  return (
    <Tile
      title="Reminders"
      icon={BellRing}
      badge={reminders.length > 0 && <span className="text-sm text-slate-500">{open} open</span>}
    >
      {reminders.length === 0 ? (
        <Empty>No reminders in the next 24 hours</Empty>
      ) : (
        <ul className="space-y-2 text-sm">
          {reminders.map((r) => (
            <li key={`${r.id}-${r.day}`}>
              <label className="flex cursor-pointer items-baseline gap-2">
                <input
                  type="checkbox"
                  className="size-4 translate-y-0.5 accent-sky-600"
                  checked={r.done}
                  disabled={!onToggle || r.can_tick === false}
                  title={r.can_tick === false ? 'Tick this off tomorrow' : undefined}
                  onChange={(e) => onToggle?.(r.id, e.target.checked)}
                />
                <span className="w-11 shrink-0 tabular-nums text-slate-500">{hhmm(r.time)}</span>
                <span className={r.done ? 'text-slate-400 line-through' : ''}>{r.text}</span>
                {!r.overdue && r.day > today && (
                  <span className="ml-auto shrink-0 rounded bg-sky-50 px-1.5 text-xs text-sky-800">
                    Tomorrow
                  </span>
                )}
                {r.overdue && r.due_date && (
                  <span className="ml-auto shrink-0 rounded bg-rose-50 px-1.5 text-xs text-rose-700">
                    Overdue · {shortDate(r.due_date)}
                  </span>
                )}
              </label>
            </li>
          ))}
        </ul>
      )}
    </Tile>
  )
}
