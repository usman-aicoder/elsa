import {
  BellPlus,
  BellRing,
  CalendarClock,
  CalendarSync,
  CircleCheck,
  Clock,
  Repeat,
  Sparkles,
  type LucideIcon,
} from 'lucide-react'
import { useState } from 'react'
import type { Reminder, ReminderIn } from '../api/client'
import ListRow from '../components/ListRow'
import PageHeader from '../components/PageHeader'
import Tile, { Empty } from '../components/Tile'
import { Motto, StatRow } from '../components/ui/StatTile'
import { ConfirmDelete, EditButton } from '../forms/FormParts'
import ReminderForm from '../forms/ReminderForm'
import { schedule, shortDate } from '../format'
import { useCrud, useReminders } from '../hooks/useData'
import { useToday } from '../hooks/useToday'

const GROUPS: { kind: Reminder['kind']; title: string; icon: LucideIcon }[] = [
  { kind: 'once', title: 'One-off', icon: CalendarClock },
  { kind: 'daily', title: 'Every day', icon: Repeat },
  { kind: 'weekly', title: 'Every week', icon: CalendarSync },
]

export default function RemindersPage() {
  const { today } = useToday()
  const reminders = useReminders()
  const crud = useCrud<ReminderIn, Reminder>('reminders', '/api/reminders')
  const [editing, setEditing] = useState<string>()
  const total = reminders.data?.length ?? 0
  const all = reminders.data ?? []
  const weekday = (new Date(`${today}T12:00:00`).getDay() + 6) % 7 // Monday is 0
  const open = all.filter((r) => r.kind === 'once' && !r.done_on)
  const overdue = open.filter((r) => r.date && r.date < today).length
  const todays = all.filter(
    (r) =>
      (r.kind === 'once' && r.date === today && !r.done_on) ||
      r.kind === 'daily' ||
      (r.kind === 'weekly' && r.weekday === weekday),
  ).length
  const repeating = all.filter((r) => r.kind !== 'once').length
  const done = all.filter((r) => r.kind === 'once' && r.done_on).length
  const stats = [
    {
      label: 'Open',
      value: open.length,
      icon: BellRing,
      foot: overdue ? `${overdue} overdue` : 'nothing overdue',
    },
    { label: 'Today', value: todays, icon: Clock, foot: 'one-off and repeating' },
    { label: 'Repeating', value: repeating, icon: Repeat, foot: 'every day or every week' },
    { label: 'Done', value: done, icon: CircleCheck, foot: 'one-off reminders ticked off' },
  ]

  return (
    <main>
      <PageHeader
        title="Reminders"
        subtitle={reminders.data ? `${total} ${total === 1 ? 'reminder' : 'reminders'}` : undefined}
        tagline={['Note', 'Nudge', 'Done']}
      />
      {reminders.data && <StatRow stats={stats} />}
      <div className="grid items-start gap-5 sm:gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)]">
        <Tile title="Add reminder" icon={BellPlus} className="lg:sticky lg:top-16">
          <ReminderForm defaultDate={today} onSave={(body) => crud.create.mutateAsync(body)} />
        </Tile>
        <Tile title="All reminders" icon={BellRing}>
          {reminders.isPending && <Empty>Loading…</Empty>}
          {reminders.data?.length === 0 && <Empty>No reminders yet</Empty>}
          <div className="space-y-6">
            {GROUPS.map(({ kind, title, icon: Icon }) => {
              const list = (reminders.data ?? []).filter((r) => r.kind === kind)
              if (list.length === 0) return null
              return (
                <section key={kind} aria-label={title}>
                  <h3 className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">
                    <Icon className="size-3.5" aria-hidden="true" />
                    {title}
                    <span className="rounded-full bg-slate-900/5 px-2 py-0.5 text-[11px] tracking-normal">
                      {list.length}
                    </span>
                  </h3>
                  <ul className="space-y-0.5">
                    {list.map((r) =>
                      editing === r.id ? (
                        <li key={r.id} className="rounded-2xl bg-slate-900/[0.03] p-3">
                          <ReminderForm
                            initial={r}
                            defaultDate={today}
                            onSave={async (body) => {
                              await crud.update.mutateAsync({ id: r.id, body })
                              setEditing(undefined)
                            }}
                            onCancel={() => setEditing(undefined)}
                          />
                        </li>
                      ) : (
                        <ListRow
                          key={r.id}
                          main={r.text}
                          aside={
                            <span
                              className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                                r.done_on
                                  ? 'bg-emerald-500/10 text-emerald-800'
                                  : 'bg-sky-500/10 text-sky-800'
                              }`}
                            >
                              {r.done_on ? `Done ${shortDate(r.done_on)}` : 'Open'}
                            </span>
                          }
                          sub={schedule(r)}
                          actions={
                            <>
                              <EditButton what={r.text} onClick={() => setEditing(r.id)} />
                              <ConfirmDelete
                                what={r.text}
                                onConfirm={() => crud.remove.mutate(r.id)}
                              />
                            </>
                          }
                        />
                      ),
                    )}
                  </ul>
                </section>
              )
            })}
          </div>
        </Tile>
      </div>
      <Motto icon={Sparkles}>Small things, done on time.</Motto>
    </main>
  )
}
