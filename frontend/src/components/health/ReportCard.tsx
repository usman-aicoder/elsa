import { Check, Circle, Flame, Sprout, Trash2, type LucideIcon } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import type { PersonHealth } from '../../api/client'
import { greeting } from '../../ambience/period'
import { primaryButton } from '../../forms/FormParts'
import { useDeleteReading } from '../../hooks/useHealth'
import FoodPhoto from '../FoodPhoto'
import type { Tone } from '../Tile'
import { Trend, WeekBars } from './HealthCharts'
import { AddReading, Goals } from './HealthForms'
import { cap, day, ICON, label, num, TONE, unit, weekday } from './healthKinds'
import PlantArt from './PlantArt'
import StatTile from '../ui/StatTile'

const n = (v: string | number | null | undefined) => (v == null ? 0 : Number(v))
const card = 'surface rounded-[1.75rem] p-5 sm:p-6'

function Card({
  title,
  children,
  className = '',
  id,
}: {
  title: string
  children: ReactNode
  className?: string
  id?: string
}) {
  return (
    <section aria-label={title} id={id} className={`${card} min-w-0 ${className}`}>
      <h2 className="mb-4 text-base font-semibold tracking-tight text-slate-800">{title}</h2>
      {children}
    </section>
  )
}

/** Whether today's goal is reached: calories is a ceiling (something eaten, not over), the
 * others a floor. */
function reached(kind: string, total: number, goal: number) {
  return kind === 'calories' ? total > 0 && total <= goal : total >= goal
}

/** The day's words, from the numbers (code, not a model). */
function cheer(p: PersonHealth): string {
  const withGoal = p.today.filter((t) => t.goal != null)
  const logged = p.today.some((t) => n(t.total) > 0)
  if (!logged) return 'Nothing logged yet today. A glass of water is a good start 💧'
  if (withGoal.length === 0) return 'Nice logging today. Set a goal below to see how close you are.'
  const met = withGoal.filter((t) => reached(t.kind, n(t.total), n(t.goal))).length
  if (met === withGoal.length) return 'Every goal reached today. Wonderful! 🌟'
  return `${met} of ${withGoal.length} goals reached today. Keep going: small steps add up.`
}

function Stat(props: {
  tone: Tone
  icon: LucideIcon
  label: string
  value: string
  unitLabel: string
  goal?: number
  total?: number
  foot: string
}) {
  return (
    <StatTile
      tone={props.tone}
      icon={props.icon}
      label={props.label}
      value={props.value}
      unit={props.unitLabel}
      foot={props.foot}
      meter={props.goal != null ? { value: props.total ?? 0, goal: props.goal } : undefined}
    />
  )
}

function average(p: PersonHealth, kind: 'calories' | 'water' | 'activity' | 'steps') {
  const week = (p.days ?? [])
    .slice(-7)
    .map((d) => n(d[kind]))
    .filter((v) => v > 0)
  return week.length ? week.reduce((a, b) => a + b, 0) / week.length : null
}

function Stats({ p }: { p: PersonHealth }) {
  const t = (kind: string) => p.today.find((x) => x.kind === kind)
  const foot = (kind: string, total: number, goal: number | undefined, u: string) => {
    const avg = average(p, kind as 'calories')
    const avgText = avg != null ? `Avg ${num(avg)} ${u} on logged days` : 'Nothing this week yet'
    if (goal == null) return avgText
    if (kind === 'calories')
      // a ceiling: what is left, or how much over
      return total > goal
        ? `${num(total - goal)} kcal over ${num(goal)} · ${avgText}`
        : `${num(goal - total)} left of ${num(goal)} · ${avgText}`
    if (reached(kind, total, goal)) return `Goal reached ✓ · ${avgText}`
    return `of ${num(goal)} ${u} · ${avgText}`
  }
  const cards = [
    { kind: 'calories', tone: 'food' as Tone, title: 'Calories today', u: 'kcal' },
    { kind: 'water', tone: 'water' as Tone, title: 'Water today', u: 'glasses' },
    { kind: 'activity', tone: 'move' as Tone, title: 'Activity today', u: 'min' },
  ]
  const steps = t('steps')
  const breaks = n(p.days?.at(-1)?.breaks)
  return (
    <section aria-label="Today" className="grid grid-cols-2 gap-4 lg:grid-cols-4">
      {cards.map((c) => {
        const x = t(c.kind)
        const total = n(x?.total)
        const goal = x?.goal != null ? n(x.goal) : undefined
        let footText = foot(c.kind, total, goal, c.u)
        if (c.kind === 'activity' && steps && n(steps.total) > 0)
          footText = `${num(n(steps.total))} steps · ${footText}`
        return (
          <Stat
            key={c.kind}
            tone={c.tone}
            icon={ICON[c.kind]}
            label={c.title}
            value={num(total)}
            unitLabel={c.u}
            goal={goal}
            total={total}
            foot={footText}
          />
        )
      })}
      <Stat
        tone="streak"
        icon={Flame}
        label="Streak"
        value={String(p.streak ?? 0)}
        unitLabel={(p.streak ?? 0) === 1 ? 'day' : 'days'}
        foot={`in a row with something logged · ${num(breaks)} break${breaks === 1 ? '' : 's'} today`}
      />
    </section>
  )
}

const METRICS = [
  { key: 'calories', label: 'Calories', u: 'kcal', tone: 'food' },
  { key: 'water', label: 'Water', u: 'glasses', tone: 'water' },
  { key: 'activity', label: 'Activity', u: 'min', tone: 'move' },
  { key: 'steps', label: 'Steps', u: 'steps', tone: 'move' },
] as const

function Week({ p }: { p: PersonHealth }) {
  const [metric, setMetric] = useState<(typeof METRICS)[number]>(METRICS[0])
  const days = (p.days ?? []).slice(-7)
  const last = days.at(-1)?.day
  const points = days.map((d) => ({
    label: d.day === last ? 'Today' : weekday(d.day),
    title: `${weekday(d.day)} ${day(d.day)}`,
    value: n(d[metric.key]),
  }))
  const goalRow = p.today.find((t) => t.kind === metric.key)
  const goal = goalRow?.goal != null ? n(goalRow.goal) : undefined
  const total = points.reduce((a, b) => a + b.value, 0)
  const logged = points.filter((x) => x.value > 0).length
  return (
    <Card title="Last 7 days" className="lg:col-span-3">
      <div className="-mt-2 mb-3 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">
          {logged > 0
            ? `${num(total)} ${metric.u} in all · avg ${num(total / logged)} on ${logged} day${logged === 1 ? '' : 's'}`
            : `No ${metric.label.toLowerCase()} logged this week`}
        </p>
        <div role="group" aria-label="Show" className="flex rounded-full bg-slate-500/10 p-1">
          {METRICS.map((m) => (
            <button
              key={m.key}
              type="button"
              aria-pressed={m.key === metric.key}
              onClick={() => setMetric(m)}
              className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                m.key === metric.key
                  ? 'surface-strong text-slate-900'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>
      <div className={`tone-${metric.tone}`}>
        <WeekBars points={points} unitLabel={metric.u} goal={goal} name={metric.label} />
      </div>
    </Card>
  )
}

function Meals({ p }: { p: PersonHealth }) {
  const rows = [...(p.meals_week ?? [])].sort((a, b) => n(b.kcal) - n(a.kcal))
  const top = rows.length ? n(rows[0].kcal) : 0
  const today = new Set(p.meals_today ?? [])
  return (
    <Card title="Meals" className="lg:col-span-2">
      <ul aria-label="Logged today" className="mb-5 flex flex-wrap gap-2">
        {['breakfast', 'lunch', 'dinner', 'snack'].map((m) => {
          const done = today.has(m)
          return (
            <li
              key={m}
              className={`flex items-center gap-1.5 rounded-full px-3 py-1 text-sm ${
                done ? 'tone-food tone-chip' : 'bg-slate-500/10 text-slate-600'
              }`}
            >
              {done ? (
                <Check className="size-3.5" aria-hidden="true" />
              ) : (
                <Circle className="size-3.5" aria-hidden="true" />
              )}
              <span className={done ? 'text-slate-800' : ''}>{cap(m)}</span>
              <span className="sr-only">{done ? 'logged today' : 'not logged today'}</span>
            </li>
          )
        })}
      </ul>
      <h3 className="mb-2 text-sm font-medium text-slate-600">Calories by meal, last 7 days</h3>
      {rows.length === 0 ? (
        <p className="text-sm text-slate-600">
          Nothing logged by meal yet. Say “breakfast: two eggs and toast” in Telegram.
        </p>
      ) : (
        <ul className="tone-food space-y-3">
          {rows.map((r) => (
            <li key={r.meal}>
              <div className="flex items-baseline justify-between gap-2 text-sm">
                <span className="font-medium text-slate-800">{cap(r.meal)}</span>
                <span className="tabular-nums text-slate-600">
                  {num(n(r.kcal))} kcal · {r.days} day{r.days === 1 ? '' : 's'}
                </span>
              </div>
              <div className="tone-track mt-1 h-2 rounded-full" aria-hidden="true">
                <div
                  className="tone-fill h-2 rounded-full"
                  style={{ width: `${top ? Math.max(3, (n(r.kcal) / top) * 100) : 0}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function Recent({ p }: { p: PersonHealth }) {
  const remove = useDeleteReading()
  const [all, setAll] = useState(false)
  const today = p.days?.at(-1)?.day
  const yesterday = p.days?.at(-2)?.day
  const when = (at: string) => {
    const d = at.slice(0, 10)
    const prefix = d === today ? 'Today' : d === yesterday ? 'Yesterday' : day(at)
    return `${prefix} ${at.slice(11, 16)}`
  }
  const shown = all ? p.recent : p.recent.slice(0, 6)
  return (
    <Card title="Recently logged">
      {p.recent.length === 0 ? (
        <p className="text-sm text-slate-600">Nothing logged yet.</p>
      ) : (
        <ul className="space-y-1">
          {shown.map((r) => {
            const Icon = ICON[r.kind] ?? Sprout
            const meal = r.kind === 'calories' && r.note.includes(':')
            const title = meal ? cap(r.note.split(':')[0]) : label(r.kind)
            const full = meal ? r.note.split(':').slice(1).join(':').trim() : r.note
            // "(photo, estimated)" / "(said, estimated)" goes to the small line as "estimated"
            const estimated = /\((?:photo|said), estimated\)$/.test(full)
            const note = full.replace(/\s*\((?:photo|said), estimated\)$/, '')
            return (
              <li key={r.id} className="group flex items-center gap-3 rounded-2xl px-1 py-1.5">
                <span
                  className={`tone-${TONE[r.kind] ?? 'neutral'} tone-chip grid size-10 shrink-0 place-items-center rounded-2xl`}
                  aria-hidden="true"
                >
                  <Icon className="size-[18px]" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium text-slate-800">
                    {title}
                    {note && <span className="font-normal text-slate-600"> · {note}</span>}
                  </span>
                  <span className="block text-xs tabular-nums text-slate-500">
                    {when(r.at)}
                    {estimated && ' · estimated'}
                  </span>
                </span>
                <span className="shrink-0 text-sm tabular-nums text-slate-700">
                  {num(Number(r.value))} {unit(r.kind)}
                </span>
                <button
                  type="button"
                  className="rounded-full p-1.5 text-slate-400 transition hover:bg-rose-50 hover:text-rose-700"
                  aria-label={`Delete ${label(r.kind)} ${Number(r.value)} of ${day(r.at)}`}
                  onClick={() => remove.mutate(r.id)}
                >
                  <Trash2 className="size-4" aria-hidden="true" />
                </button>
              </li>
            )
          })}
        </ul>
      )}
      {p.recent.length > 6 && (
        <button
          type="button"
          onClick={() => setAll(!all)}
          className="mt-2 text-sm font-medium text-sky-700 hover:underline"
        >
          {all ? 'Show fewer' : `Show all ${p.recent.length}`}
        </button>
      )}
    </Card>
  )
}

function Body({ p }: { p: PersonHealth }) {
  const sugarGoal = p.goals.find((g) => g.kind === 'sugar')
  const weightGoal = p.goals.find((g) => g.kind === 'weight')
  const change = p.weight_change_week != null ? Number(p.weight_change_week) : null
  return (
    <Card title="Weight and blood sugar">
      <div className="space-y-6 text-sm">
        <section aria-label={`${p.name} weight`}>
          <h3 className="text-slate-600">Weight</h3>
          {p.weight == null ? (
            <p className="mt-1 text-slate-600">Nothing logged yet.</p>
          ) : (
            <p className="mt-0.5">
              <span className="text-2xl font-semibold tracking-tight text-slate-900">
                {Number(p.weight)} kg
              </span>
              {change != null && change !== 0 && (
                <span className="text-slate-700">
                  {' '}
                  {change > 0 ? '▲ +' : '▼ '}
                  {change.toFixed(1)} this week
                </span>
              )}
              {weightGoal && <span className="text-slate-600"> · goal {weightGoal.text}</span>}
            </p>
          )}
          {p.weight_series.length > 1 && (
            <Trend
              points={p.weight_series}
              unitLabel="kg"
              line={weightGoal ? Number(weightGoal.value) : undefined}
            />
          )}
        </section>
        <section aria-label={`${p.name} sugar`}>
          <h3 className="text-slate-600">Blood sugar</h3>
          {p.sugar == null ? (
            <p className="mt-1 text-slate-600">Nothing logged yet.</p>
          ) : (
            <p className="mt-0.5">
              <span className="text-2xl font-semibold tracking-tight text-slate-900">
                {Number(p.sugar)} mmol/L
              </span>
              {p.sugar_note && <span className="text-slate-600"> · {p.sugar_note}</span>}
              {p.sugar_week && <span className="text-slate-600"> · {p.sugar_week}</span>}
            </p>
          )}
          {sugarGoal && <p className="text-slate-600">Blood sugar: {sugarGoal.text}</p>}
          {p.sugar_series.length > 1 && (
            <Trend
              points={p.sugar_series}
              unitLabel="mmol/L"
              band={
                sugarGoal?.high != null
                  ? [Number(sugarGoal.value), Number(sugarGoal.high)]
                  : undefined
              }
            />
          )}
        </section>
      </div>
    </Card>
  )
}

function About({ p }: { p: PersonHealth }) {
  const a = p.about
  return (
    <Card title="Goals and reminders">
      <div className="space-y-4 text-sm">
        {a?.text || a?.note || a?.reminders ? (
          <section aria-label={`About ${p.name}`} className="space-y-1 text-slate-700">
            {a.text && <p>{a.text}</p>}
            {a.note && <p>Keep in mind: {a.note}</p>}
            {a.reminders && (
              <p className="text-slate-600">
                {cap(a.reminders)} (in Telegram; change with “health setup reminders”)
              </p>
            )}
          </section>
        ) : (
          <p className="text-slate-600">
            Say “health setup” to Elsa in Telegram and it asks for the details, goals and reminders.
          </p>
        )}
        <Goals person={p} />
      </div>
    </Card>
  )
}

export default function ReportCard({ p }: { p: PersonHealth }) {
  return (
    <div className="space-y-5 sm:space-y-6">
      <section
        aria-label={p.name}
        className="surface tone-food tone-card relative flex items-center gap-6 overflow-hidden rounded-[2rem] p-6 sm:p-8"
      >
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium tracking-wide text-slate-600">Report card</p>
          <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">
            {greeting(new Date())}, {p.name}!
          </h1>
          <p className="mt-2 max-w-prose text-[15px] leading-relaxed text-slate-700">{cheer(p)}</p>
          <a href="#log" className={`${primaryButton} mt-5 inline-flex`}>
            Log something
          </a>
        </div>
        <PlantArt className="hidden size-36 shrink-0 sm:block lg:size-44" />
      </section>

      <Stats p={p} />

      <div className="grid gap-5 sm:gap-6 lg:grid-cols-5">
        <Week p={p} />
        <Meals p={p} />
      </div>

      <div className="grid gap-5 sm:gap-6 lg:grid-cols-2">
        <Recent p={p} />
        <Body p={p} />
      </div>

      <div className="grid gap-5 sm:gap-6 lg:grid-cols-2">
        <Card title="Log something" id="log" className="scroll-mt-24">
          <div className="space-y-4 text-sm">
            <AddReading person={p.name} />
            <FoodPhoto person={p.name} />
            <p className="text-slate-600">
              Or tell Elsa in Telegram: “breakfast: two eggs and toast”, “drank 2 glasses of water”,
              “walked 30 minutes”.
            </p>
          </div>
        </Card>
        <About p={p} />
      </div>

      <div className="surface tone-move tone-card flex flex-wrap items-center gap-4 rounded-3xl px-5 py-4">
        <span className="tone-chip grid size-10 place-items-center rounded-2xl" aria-hidden="true">
          <Sprout className="size-5" />
        </span>
        <p className="min-w-0 flex-1 text-sm text-slate-700">
          <span className="font-display text-base font-semibold text-slate-800">
            Small steps every day add up.
          </span>{' '}
          Water and a short break come every hour in Telegram, and the report card each night.
        </p>
      </div>
    </div>
  )
}
