import { BellRing, CalendarDays, CalendarRange, MonitorSmartphone, Sun, Wallet } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import type { TileId } from '../api/client'
import { useAppearance } from '../appearance'
import ChatPanel from '../components/chat/ChatPanel'
import DatesBanner from '../components/DatesBanner'
import { renderTile, TILES, type TileContext } from '../components/homeTiles'
import TodayTile from '../components/TodayTile'
import ErrorBoundary from '../components/ui/ErrorBoundary'
import Sheet from '../components/ui/Sheet'
import { Motto, StatRow } from '../components/ui/StatTile'
import WarningsBanner from '../components/WarningsBanner'
import { money } from '../format'
import { useDashboard } from '../hooks/useDashboard'
import { useSetReminderDone } from '../hooks/useData'
import { useStatus } from '../hooks/useStatus'

const round =
  'grid size-14 place-items-center rounded-full surface text-slate-700 transition group-hover:text-sky-700 group-hover:scale-105 sm:size-[3.75rem]'

export default function Dashboard() {
  const status = useStatus()
  const dash = useDashboard()
  const setDone = useSetReminderDone()
  const a = useAppearance()
  const [openTile, setOpenTile] = useState<TileId | null>(null)
  const d = dash.data

  const home = a.tiles.filter((t) => t.place === 'home').map((t) => t.id)
  const more = a.tiles.filter((t) => t.place === 'more').map((t) => t.id)
  const ctx: TileContext | null = d
    ? { d, status, onToggleReminder: (id, done) => setDone.mutate({ id, done }) }
    : null

  const todayEvents = d ? (d.week.find((w) => w.date === d.today.date)?.events ?? []) : []
  const nextToday = todayEvents.find(
    (e) => !e.all_day && (e.start ?? '') >= d!.today.now.slice(11, 16),
  )
  const openReminders = d ? d.reminders.filter((r) => !r.done) : []
  const overdue = openReminders.filter((r) => r.overdue).length
  const weekCount = d ? d.week.reduce((n, w) => n + w.events.length, 0) : 0
  const busyDays = d ? d.week.filter((w) => w.events.length > 0).length : 0
  const budget = d?.budget
  const stats = d
    ? [
        {
          label: 'Today',
          value: todayEvents.length,
          unit: todayEvents.length === 1 ? 'plan' : 'plans',
          icon: CalendarDays,
          foot: nextToday
            ? `next: ${nextToday.title} · ${nextToday.start?.slice(0, 5)}`
            : todayEvents.length
              ? 'all for today'
              : 'a free day',
        },
        {
          label: 'Reminders',
          value: openReminders.length,
          unit: 'open',
          icon: BellRing,
          foot: overdue ? `${overdue} overdue` : 'nothing overdue',
        },
        {
          label: 'Spent this month',
          value: money(d.money.month.total, d.money.currency),
          icon: Wallet,
          meter: budget ? { value: Number(budget.spent), goal: Number(budget.monthly) } : undefined,
          foot: budget
            ? `${money(budget.left, d.money.currency)} left of the budget`
            : 'no monthly budget set',
        },
        {
          label: 'This week',
          value: weekCount,
          unit: weekCount === 1 ? 'event' : 'events',
          icon: CalendarRange,
          foot: `${busyDays} ${busyDays === 1 ? 'day' : 'days'} with plans`,
        },
      ]
    : []

  return (
    <main className="space-y-5 sm:space-y-6">
      {d ? (
        <TodayTile today={d.today} weather={d.weather} name={a.name} clock24h={a.clock_24h} />
      ) : (
        <div className="h-40" />
      )}
      {d && <WarningsBanner warnings={d.warnings} />}
      {d && (
        <div className="[&>section]:mb-0">
          <StatRow stats={stats} label="Today at a glance" />
        </div>
      )}
      {!d && dash.isPending && <p className="on-backdrop-muted">Loading your week…</p>}
      {!d && dash.isError && (
        <p role="alert" className="surface rounded-2xl p-4 text-rose-800">
          Can't load the dashboard. Is the Pi running?
        </p>
      )}
      {d && <DatesBanner dates={d.important_dates ?? []} days={a.dates_banner_days} />}
      <ChatPanel />

      {/* Things that do not need the main screen: round buttons that open a popup */}
      <nav
        aria-label="More"
        className="flex gap-4 overflow-x-auto pb-1 [scrollbar-width:none] sm:gap-6"
      >
        {ctx &&
          more.map((id) => {
            const { label, icon: Icon } = TILES[id]
            return (
              <button
                key={id}
                type="button"
                onClick={() => setOpenTile(id)}
                className="group flex w-16 shrink-0 flex-col items-center gap-1.5"
              >
                <span className={round}>
                  <Icon className="size-5" aria-hidden="true" />
                </span>
                <span className="on-backdrop truncate text-xs font-medium">{label}</span>
              </button>
            )
          })}
        <Link to="/display" className="group flex w-16 shrink-0 flex-col items-center gap-1.5">
          <span className={round}>
            <MonitorSmartphone className="size-5" aria-hidden="true" />
          </span>
          <span className="on-backdrop text-xs font-medium">Display</span>
        </Link>
      </nav>

      {ctx && (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 sm:gap-6 xl:grid-cols-3">
          {home.map((id, i) => (
            <div
              key={id}
              className={`min-w-0 ${TILES[id].wide ? 'md:col-span-2' : ''} [&>section]:h-full`}
              style={{ animation: `rise 0.5s ease-out ${Math.min(i, 6) * 50}ms both` }}
            >
              <ErrorBoundary label={TILES[id].label}>{renderTile(id, ctx)}</ErrorBoundary>
            </div>
          ))}
        </div>
      )}

      {ctx && (
        <Sheet
          open={openTile !== null}
          onClose={() => setOpenTile(null)}
          title={openTile ? TILES[openTile].label : ''}
        >
          {openTile && (
            <ErrorBoundary label={TILES[openTile].label}>{renderTile(openTile, ctx)}</ErrorBoundary>
          )}
        </Sheet>
      )}
      {d && <Motto icon={Sun}>Make today a good day.</Motto>}
    </main>
  )
}
