import { useState } from 'react'
import type { Reminder, ReminderIn, RouteOption, Routes } from '../../api/client'
import { useCrud } from '../../hooks/useData'

const ICON: Record<string, string> = {
  walk: '🚶',
  bus: '🚌',
  metro: '🚇',
  train: '🚆',
  tram: '🚋',
  boat: '⛴',
  taxi: '🚕',
}

/** "13:05" from an ISO time with its offset, as the Pi sent it (Stockholm time). */
const hhmm = (iso: string) => iso.slice(11, 16)
const changes = (n: number) => (n === 0 ? 'direct' : `${n} change${n === 1 ? '' : 's'}`)

/** Ways to get there with SL. Pick one for the steps, and a reminder to leave. */
export default function RouteView({ routes }: { routes: Routes }) {
  const [open, setOpen] = useState<number>()
  return (
    <div className="mt-1 space-y-1">
      <p className="text-slate-600">
        From {routes.start} to {routes.event || routes.end}, {routes.asked}
      </p>
      <ul aria-label="Ways to go" className="space-y-1">
        {routes.options.map((o, i) => (
          <li key={o.depart + i} className="rounded-lg border border-slate-200">
            <button
              type="button"
              className="flex w-full flex-wrap items-baseline gap-x-2 px-2 py-1 text-left hover:bg-slate-50"
              aria-expanded={open === i}
              onClick={() => setOpen(open === i ? undefined : i)}
            >
              <span className="font-medium tabular-nums">
                {hhmm(o.depart)} → {hhmm(o.arrive)}
              </span>
              <span className="text-slate-500">
                {o.minutes} min, {changes(o.changes)}
              </span>
              <span>{o.summary}</span>
            </button>
            {open === i && <Steps routes={routes} option={o} />}
          </li>
        ))}
      </ul>
      {routes.note && <p className="text-slate-600">{routes.note}</p>}
    </div>
  )
}

function Steps({ routes, option }: { routes: Routes; option: RouteOption }) {
  const reminders = useCrud<ReminderIn, Reminder>('reminders', '/api/reminders')
  const leave = option.leave_at
  const later = new Date(leave).getTime() > Date.now()
  return (
    <div className="space-y-1 border-t border-slate-200 px-2 py-1">
      <ol className="space-y-0.5">
        {option.legs.map((leg, n) => (
          <li key={n}>
            {ICON[leg.mode] ?? '•'}{' '}
            {leg.mode === 'walk' ? (
              <>
                Walk {leg.minutes} min to {leg.end}
              </>
            ) : (
              <>
                <span className="tabular-nums">{hhmm(leg.depart)}</span> {leg.mode} {leg.line}
                {leg.direction && ` towards ${leg.direction}`} from {leg.start}
                {leg.platform && ` (platform ${leg.platform})`} → {leg.end}{' '}
                <span className="tabular-nums">{hhmm(leg.arrive)}</span>
              </>
            )}
          </li>
        ))}
      </ol>
      {later && !reminders.create.isSuccess && (
        <button
          type="button"
          className="rounded-lg bg-sky-700 px-3 py-1 text-sm font-medium text-white hover:bg-sky-800 disabled:opacity-60"
          disabled={reminders.create.isPending}
          onClick={() =>
            reminders.create.mutate({
              kind: 'once',
              date: leave.slice(0, 10),
              time: hhmm(leave),
              text: `Leave for ${routes.end} (${option.summary}, ${hhmm(option.depart)})`.slice(
                0,
                200,
              ),
            })
          }
        >
          ⏰ Remind me at {hhmm(leave)} to leave
        </button>
      )}
      {reminders.create.isSuccess && (
        <p role="status" className="text-emerald-800">
          Reminder set for {hhmm(leave)}.
        </p>
      )}
      {reminders.create.isError && (
        <p role="alert" className="text-rose-800">
          {reminders.create.error.message}
        </p>
      )}
    </div>
  )
}
