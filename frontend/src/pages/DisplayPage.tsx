import { BellRing, CalendarDays, Maximize, Minimize, X } from 'lucide-react'
import { useEffect, useState, type MouseEvent, type ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { greeting, usePeriod } from '../ambience/period'
import { useAppearance } from '../appearance'
import NewsTicker from '../components/NewsTicker'
import WeatherIcon from '../components/WeatherIcon'
import { dateWhen, eventTime, hhmm, longDate } from '../format'
import { useDashboard } from '../hooks/useDashboard'
import { useServerClock } from '../hooks/useServerClock'

/** Keep the screen on while the display is showing. Browsers allow this only on https or
 *  localhost; on plain http over the home network the tablet's own setting decides. */
function useWakeLock() {
  useEffect(() => {
    if (!('wakeLock' in navigator)) return
    let lock: WakeLockSentinel | null = null
    const take = () => {
      if (document.visibilityState === 'visible') {
        navigator.wakeLock.request('screen').then(
          (l) => (lock = l),
          () => {},
        )
      }
    }
    take()
    document.addEventListener('visibilitychange', take)
    return () => {
      document.removeEventListener('visibilitychange', take)
      lock?.release().catch(() => {})
    }
  }, [])
}

function Card({
  title,
  icon: Icon,
  children,
}: {
  title: string
  icon: typeof BellRing
  children: ReactNode
}) {
  return (
    <section aria-label={title} className="surface rounded-[1.75rem] p-5">
      <h2 className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-slate-600">
        <Icon className="size-4 text-sky-700" aria-hidden="true" />
        {title}
      </h2>
      {children}
    </section>
  )
}

function Clock({ now, tz, h24 }: { now: string; tz: string; h24: boolean }) {
  const clock = useServerClock(now, tz, !h24)
  return (
    <p className="on-backdrop figure text-[clamp(5.5rem,17vw,13rem)] font-semibold leading-[0.9]">
      {clock}
    </p>
  )
}

/**
 * The tablet-on-a-stand view: big clock, the day at a glance, headlines. Content stays in
 * the top two thirds so the landscape shows below. A tap anywhere opens the full app.
 */
export default function DisplayPage() {
  const d = useDashboard().data
  const a = useAppearance()
  const night = usePeriod() === 'night'
  const navigate = useNavigate()
  const [full, setFull] = useState(() => !!document.fullscreenElement)
  const [minute, setMinute] = useState(() => new Date().getMinutes())
  useWakeLock()

  useEffect(() => {
    const onChange = () => setFull(!!document.fullscreenElement)
    document.addEventListener('fullscreenchange', onChange)
    const t = setInterval(() => setMinute(new Date().getMinutes()), 60_000)
    return () => {
      document.removeEventListener('fullscreenchange', onChange)
      clearInterval(t)
    }
  }, [])

  function open(e: MouseEvent) {
    if ((e.target as HTMLElement).closest('a,button,input,label')) return
    navigate('/')
  }

  function toggleFull() {
    if (document.fullscreenElement) document.exitFullscreen?.()
    else document.documentElement.requestFullscreen?.().catch(() => {})
  }

  const todays = d?.week.find((day) => day.date === d.today.date)?.events ?? []
  const open_ = d?.reminders.filter((r) => !r.done) ?? []
  const date = d?.important_dates?.[0]
  const forecast = d?.weather?.daily.find((x) => x.date === d.today.date)
  // Drift a few pixels each minute so nothing burns into an always-on screen
  const drift = { transform: `translate(${(minute % 7) - 3}px, ${(minute % 5) - 2}px)` }

  return (
    <div className="flex min-h-dvh flex-col overflow-x-hidden" onClick={open}>
      {a.ticker && <NewsTicker news={d?.news} speed={a.ticker_speed} />}
      <div className="absolute right-4 top-14 z-10 flex gap-2">
        <button
          type="button"
          onClick={toggleFull}
          aria-label={full ? 'Leave full screen' : 'Full screen'}
          className="surface grid size-11 place-items-center rounded-full text-slate-700"
        >
          {full ? (
            <Minimize className="size-5" aria-hidden="true" />
          ) : (
            <Maximize className="size-5" aria-hidden="true" />
          )}
        </button>
        <button
          type="button"
          onClick={() => navigate('/')}
          aria-label="Open Elsa"
          className="surface grid size-11 place-items-center rounded-full text-slate-700"
        >
          <X className="size-5" aria-hidden="true" />
        </button>
      </div>

      <main
        className="grid flex-1 content-start gap-8 px-6 pb-[30vh] pt-10 sm:px-10 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)] lg:gap-14 lg:px-14 lg:pt-14"
        style={drift}
      >
        <div>
          <p className="on-backdrop-muted text-xl font-medium sm:text-2xl">
            {greeting(new Date())}
            {a.name && `, ${a.name}`}
          </p>
          {d ? (
            <Clock now={d.today.now} tz={d.today.timezone} h24={a.clock_24h} />
          ) : (
            <div className="h-40" />
          )}
          {d && (
            <p className="on-backdrop mt-3 text-2xl font-medium sm:text-3xl">
              {longDate(d.today.date)}
            </p>
          )}
          {d?.weather && (
            <div className="on-backdrop mt-6 flex items-center gap-4">
              <WeatherIcon
                code={d.weather.current.weather_code}
                night={night}
                className="size-14 stroke-[1.4]"
              />
              <p className="text-lg">
                <span className="figure text-4xl font-semibold">
                  {Math.round(d.weather.current.temperature_c)}°
                </span>{' '}
                {d.weather.current.description}
                {forecast && (
                  <span className="on-backdrop-muted block text-base">
                    High {Math.round(forecast.max_c)}° · Low {Math.round(forecast.min_c)}°
                    {forecast.precipitation_probability != null &&
                      ` · Rain ${forecast.precipitation_probability}%`}
                  </span>
                )}
              </p>
            </div>
          )}
        </div>

        {d && (
          <div className="space-y-4 self-start">
            {date && date.days < 14 && (
              <div className="surface flex items-center gap-4 rounded-[1.75rem] p-5">
                <span className="text-3xl" aria-hidden="true">
                  {date.days === 0 ? '🎉' : '🗓️'}
                </span>
                <div>
                  <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-600">
                    {dateWhen(date)}
                  </p>
                  <p className="text-lg font-semibold tracking-tight">{date.label}</p>
                </div>
              </div>
            )}
            <Card title="Today" icon={CalendarDays}>
              {todays.length === 0 ? (
                <p className="text-slate-600">Nothing planned</p>
              ) : (
                <ul className="space-y-2">
                  {todays.slice(0, 4).map((e) => (
                    <li key={e.id} className="flex items-baseline gap-3">
                      <span className="w-24 shrink-0 text-sm tabular-nums text-slate-600">
                        {eventTime(e)}
                      </span>
                      <span className="text-lg font-medium leading-snug">{e.title}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            {open_.length > 0 && (
              <Card title="Reminders" icon={BellRing}>
                <ul className="space-y-1.5">
                  {open_.slice(0, 4).map((r) => (
                    <li key={r.id} className="flex items-baseline gap-3">
                      <span className="w-24 shrink-0 text-sm tabular-nums text-slate-600">
                        {r.overdue ? 'Overdue' : r.time ? hhmm(r.time) : 'Today'}
                      </span>
                      <span className="text-lg leading-snug">{r.text}</span>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </div>
        )}
      </main>
    </div>
  )
}
