import { format, parseISO } from 'date-fns'
import {
  ChevronLeft,
  ChevronRight,
  ChefHat,
  CalendarCheck,
  Flame,
  Target,
  ListChecks,
  Pencil,
  RefreshCw,
  Shuffle,
  Plus,
  UtensilsCrossed,
  X,
} from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import type { Food, FoodDay, FoodOut, Meal } from '../api/client'
import FrontierWeekPlan from '../components/FrontierWeekPlan'
import PageHeader from '../components/PageHeader'
import Tile, { Empty } from '../components/Tile'
import { Motto, StatRow } from '../components/ui/StatTile'
import Sheet from '../components/ui/Sheet'
import {
  aboutKcal,
  dayCalories,
  MEALS,
  mealLabel,
  shiftWeek,
  useFood,
  useFoodActions,
  useFoodLibrary,
  weekLabel,
} from '../food'
import FoodForm from '../forms/FoodForm'
import { Field, inputClass, primaryButton, quietButton } from '../forms/FormParts'
import { useToday } from '../hooks/useToday'

type Open = { date: string; meal: Meal; mode: 'view' | 'choose' | 'edit' } | null

const round =
  'grid size-9 place-items-center rounded-full text-slate-600 transition hover:bg-slate-900/5 hover:text-slate-900'

function WeekPicker({ start, onChange }: { start: string; onChange: (week: string) => void }) {
  return (
    <div className="surface flex items-center gap-1 rounded-full p-1">
      <button
        type="button"
        aria-label="Previous week"
        className={round}
        onClick={() => onChange(shiftWeek(start, -1))}
      >
        <ChevronLeft className="size-4" aria-hidden="true" />
      </button>
      <span
        aria-live="polite"
        className="min-w-32 text-center text-sm font-semibold text-slate-900"
      >
        {weekLabel(start)}
      </span>
      <button
        type="button"
        aria-label="Next week"
        className={round}
        onClick={() => onChange(shiftWeek(start, 1))}
      >
        <ChevronRight className="size-4" aria-hidden="true" />
      </button>
    </div>
  )
}

export default function FoodPage() {
  const { today } = useToday()
  const [week, setWeek] = useState<string>()
  const food = useFood(week)
  const actions = useFoodActions()
  const [open, setOpen] = useState<Open>(null)
  const data = food.data

  if (food.isError && /not found/i.test(food.error.message)) {
    return (
      <main>
        <PageHeader title="Food" />
        <Tile title="Food needs the latest Elsa on the Pi" icon={UtensilsCrossed}>
          <p className="text-sm text-slate-600">
            Pull the new version on the Pi and restart the backend; see deploy/PI_SETUP.md.
          </p>
        </Tile>
      </main>
    )
  }

  const todayPlan = data?.week.days.find((d) => d.date === today)
  const subtitle = !data
    ? undefined
    : todayPlan && todayPlan.calories != null
      ? `Today: ${dayCalories(todayPlan, data.calories)}`
      : `${data.foods.length} ${data.foods.length === 1 ? 'food' : 'foods'} to plan from`
  const days = data?.week.days ?? []
  const planned = days.reduce(
    (n, d) => n + [d.breakfast, d.lunch, d.dinner].filter(Boolean).length,
    0,
  )
  const counted = days.filter((d) => d.calories != null)
  const avg = counted.length
    ? Math.round(counted.reduce((n, d) => n + (d.calories ?? 0), 0) / counted.length)
    : null
  const stats = [
    {
      label: 'Meals planned',
      value: planned,
      unit: `of ${days.length * 3}`,
      icon: CalendarCheck,
      foot: 'breakfast, lunch and dinner this week',
    },
    {
      label: 'A planned day',
      value: avg != null ? avg.toLocaleString('en-GB') : '—',
      unit: avg != null ? 'kcal' : undefined,
      icon: Flame,
      foot: avg != null ? `on average, over ${counted.length} days` : 'add calories to dishes',
    },
    { label: 'Dishes', value: data?.foods.length ?? 0, icon: ChefHat, foot: 'to plan from' },
    {
      label: 'Daily target',
      value: data?.calories ? data.calories.toLocaleString('en-GB') : '—',
      unit: data?.calories ? 'kcal' : undefined,
      icon: Target,
      foot: data?.calories ? 'set in Settings → Food' : 'none set (Settings → Food)',
    },
  ]

  return (
    <main>
      <PageHeader
        title="Food"
        subtitle={subtitle}
        tagline={['Plan', 'Cook', 'Enjoy']}
        actions={
          data && (
            <div className="flex flex-wrap items-center gap-2">
              <WeekPicker start={data.week.start} onChange={setWeek} />
              {data.foods.length > 0 && (
                <button
                  type="button"
                  onClick={() => actions.replan.mutate(data.week.start)}
                  disabled={actions.replan.isPending}
                  className="surface inline-flex h-11 items-center gap-1.5 rounded-full px-4 text-sm font-medium text-slate-800 transition hover:text-sky-800 disabled:opacity-50"
                >
                  <RefreshCw
                    className={`size-4 ${actions.replan.isPending ? 'animate-spin' : ''}`}
                    aria-hidden="true"
                  />
                  Plan again
                </button>
              )}
            </div>
          )
        }
      />
      {data && <StatRow stats={stats} />}
      {food.isPending && <p className="on-backdrop-muted">Loading the week…</p>}
      {food.isError && !data && (
        <p role="alert" className="surface rounded-2xl p-4 text-rose-800">
          {food.error.message}
        </p>
      )}
      {actions.replan.isError && (
        <p role="alert" className="surface mb-4 rounded-2xl p-4 text-sm text-rose-800">
          {actions.replan.error.message}
        </p>
      )}
      {data && data.foods.length > 0 && <FrontierWeekPlan week={data.week.start} />}

      {data && data.foods.length === 0 && (
        <Tile title="No foods yet" icon={UtensilsCrossed}>
          <p className="mb-4 max-w-prose text-sm text-slate-600">
            Tell Elsa what you usually eat for breakfast, lunch and dinner, and she plans the week
            from it.
          </p>
          <Link to="/settings#food" className={primaryButton}>
            Pick the foods you eat
          </Link>
        </Tile>
      )}

      {data && data.foods.length > 0 && (
        <>
          <MissingMeals data={data} />
          {!data.week.planned && (
            <div className="surface mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
              <p className="text-sm text-slate-700">This week has no plan yet.</p>
              <button
                type="button"
                className={primaryButton}
                onClick={() => actions.replan.mutate(data.week.start)}
              >
                Plan this week
              </button>
            </div>
          )}
          <ol aria-label="Week plan" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-7">
            {data.week.days.map((day) => (
              <DayCard
                key={day.date}
                day={day}
                data={data}
                today={today}
                onOpen={(meal) => setOpen({ date: day.date, meal, mode: 'view' })}
              />
            ))}
          </ol>
          <p className="on-backdrop-muted mt-4 text-sm">
            Elsa plans from{' '}
            <Link to="/settings#food" className="font-medium underline underline-offset-2">
              your foods
            </Link>
            . Calories are rough figures for one serving.
          </p>
        </>
      )}

      {data && (
        <MealSheet open={open} data={data} onChange={setOpen} onClose={() => setOpen(null)} />
      )}
      <Motto icon={ChefHat}>Cook simple, eat well.</Motto>
    </main>
  )
}

/** "No breakfast or lunch foods yet": those meals stay empty until there are some. */
function MissingMeals({ data }: { data: FoodOut }) {
  const missing = MEALS.filter((m) => !data.foods.some((f) => f.meals.includes(m.value)))
  if (missing.length === 0) return null
  const names = missing.map((m) => m.label.toLowerCase())
  const list = names.length > 1 ? `${names.slice(0, -1).join(', ')} or ${names.at(-1)}` : names[0]
  return (
    <div className="surface mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
      <p className="text-sm text-slate-700">
        No {list} foods yet, so Elsa can't plan {names.length > 1 ? 'those meals' : 'it'}. Tap a
        meal and choose a common food, or pick yours in Settings.
      </p>
      <Link to="/settings#food" className={primaryButton}>
        Pick foods
      </Link>
    </div>
  )
}

function DayCard(props: {
  day: FoodDay
  data: FoodOut
  today: string
  onOpen: (meal: Meal) => void
}) {
  const { day, data, today, onOpen } = props
  const date = parseISO(day.date)
  const isToday = day.date === today
  const past = day.date < today
  const byId = (id: string | null | undefined) => data.foods.find((f) => f.id === id)
  return (
    <li
      aria-label={format(date, 'EEEE d MMMM')}
      aria-current={isToday ? 'date' : undefined}
      className={`surface flex min-w-0 flex-col rounded-[1.5rem] p-3 ${
        isToday ? 'ring-2 ring-sky-500' : ''
      } ${past ? 'opacity-75' : ''}`}
    >
      <p
        className={`px-1.5 pb-2 text-sm font-semibold ${isToday ? 'text-sky-800' : 'text-slate-800'}`}
      >
        {format(date, 'EEE d MMM')}
        {isToday && <span className="ml-1.5 text-xs font-medium text-sky-700">Today</span>}
      </p>
      <ul className="flex flex-1 flex-col gap-1.5">
        {MEALS.map((m) => {
          const f = byId(day[m.value])
          return (
            <li key={m.value}>
              <button
                type="button"
                onClick={() => onOpen(m.value)}
                aria-label={`${m.label}: ${f?.name ?? 'nothing planned'}`}
                className="w-full rounded-xl bg-white/45 px-2.5 py-2 text-left transition hover:bg-white/80"
              >
                <span className="block text-[11px] font-medium uppercase tracking-wide text-slate-500">
                  {m.label}
                </span>
                <span
                  className={`block text-sm leading-snug ${f ? 'text-slate-900' : 'italic text-slate-400'}`}
                >
                  {f?.name ?? 'Nothing yet'}
                </span>
              </button>
            </li>
          )
        })}
      </ul>
      {day.calories != null && (
        <p className="figure mt-2 flex items-center gap-1 px-1.5 text-xs text-slate-600">
          <Flame className="size-3.5 text-amber-600" aria-hidden="true" />
          {dayCalories(day, data.calories, true)}
        </p>
      )}
    </li>
  )
}

type Choice = { key: string; name: string; calories?: number | null }

function FoodChoices(props: {
  title: string
  items: Choice[]
  current?: string
  disabled: boolean
  onPick: (item: Choice) => void
}) {
  if (props.items.length === 0) return null
  return (
    <section aria-label={props.title}>
      <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">
        {props.title}
      </h3>
      <ul className="grid gap-2 sm:grid-cols-2">
        {props.items.map((f) => (
          <li key={f.key}>
            <button
              type="button"
              disabled={props.disabled}
              aria-pressed={f.name === props.current}
              onClick={() => props.onPick(f)}
              className="flex w-full items-center justify-between gap-3 rounded-2xl border border-slate-900/10 bg-white/60 px-4 py-3 text-left text-sm transition hover:border-sky-500/50 disabled:opacity-50 aria-pressed:border-sky-500 aria-pressed:bg-sky-500/10"
            >
              <span className="font-medium text-slate-900">{f.name}</span>
              <span className="figure shrink-0 text-xs text-slate-500">
                {aboutKcal(f.calories)}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

function MealSheet(props: {
  open: Open
  data: FoodOut
  onChange: (open: Open) => void
  onClose: () => void
}) {
  const { open, data, onChange, onClose } = props
  const actions = useFoodActions()
  const day = open ? data.week.days.find((d) => d.date === open.date) : undefined
  const food: Food | undefined =
    open && day ? data.foods.find((f) => f.id === day[open.meal]) : undefined
  const when = open ? `${mealLabel(open.meal)}, ${format(parseISO(open.date), 'EEEE d MMMM')}` : ''
  const pending = actions.setSlot.isPending
  const library = useFoodLibrary()
  const [typed, setTyped] = useState('')
  const [typedError, setTypedError] = useState<string>()
  const mine = open ? data.foods.filter((f) => f.meals.includes(open.meal)) : []
  const have = new Set(data.foods.map((f) => f.name.toLowerCase()))
  const starters = open
    ? (library.data ?? []).filter(
        (f) => f.meals.includes(open.meal) && !have.has(f.name.toLowerCase()),
      )
    : []

  const setSlot = (body: { food?: string | null; swap?: boolean; name?: string }) =>
    open &&
    actions.setSlot.mutate(
      { date: open.date, meal: open.meal, ...body },
      {
        onSuccess: () => {
          setTyped('')
          onChange({ ...open, mode: 'view' })
        },
      },
    )

  return (
    <Sheet
      open={open !== null}
      onClose={onClose}
      title={open?.mode === 'choose' ? `Change ${open.meal}` : (food?.name ?? when)}
    >
      {open && open.mode === 'view' && (
        <div className="space-y-5">
          <p className="text-sm text-slate-600">
            {food ? when : 'Nothing is planned for this meal.'}
            {food?.calories != null && (
              <span className="figure font-medium text-slate-800">
                {' '}
                · {aboutKcal(food.calories)}
              </span>
            )}
          </p>
          {day && day.calories != null && food && (
            <p className="figure flex items-center gap-1.5 text-sm text-slate-600">
              <Flame className="size-4 text-amber-600" aria-hidden="true" />
              The whole day: {dayCalories(day, data.calories)}
            </p>
          )}
          {food && (food.ingredients.length > 0 || food.steps.length > 0) ? (
            <div className="grid gap-5 sm:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
              {food.ingredients.length > 0 && (
                <section aria-label="Ingredients">
                  <h3 className="mb-2 text-sm font-semibold text-slate-800">Ingredients</h3>
                  <ul className="space-y-1 text-sm text-slate-700">
                    {food.ingredients.map((i) => (
                      <li key={i} className="flex gap-2">
                        <span
                          aria-hidden="true"
                          className="mt-2 size-1.5 shrink-0 rounded-full bg-sky-600"
                        />
                        {i}
                      </li>
                    ))}
                  </ul>
                </section>
              )}
              {food.steps.length > 0 && (
                <section aria-label="Steps">
                  <h3 className="mb-2 text-sm font-semibold text-slate-800">Steps</h3>
                  <ol className="space-y-2 text-sm text-slate-700">
                    {food.steps.map((s, n) => (
                      <li key={s} className="flex gap-2.5">
                        <span className="figure grid size-5 shrink-0 place-items-center rounded-full bg-sky-500/15 text-[11px] font-semibold text-sky-800">
                          {n + 1}
                        </span>
                        {s}
                      </li>
                    ))}
                  </ol>
                </section>
              )}
            </div>
          ) : (
            food && <Empty>No recipe yet. Edit it to add the ingredients and steps.</Empty>
          )}
          {actions.setSlot.isError && (
            <p role="alert" className="rounded-2xl bg-rose-50 px-4 py-3 text-sm text-rose-800">
              {actions.setSlot.error.message}
            </p>
          )}
          <div className="flex flex-wrap gap-2 border-t border-slate-900/[0.06] pt-4">
            <button
              type="button"
              className={primaryButton}
              disabled={pending}
              onClick={() => setSlot({ swap: true })}
            >
              <Shuffle className="size-4" aria-hidden="true" />
              {food ? 'Something else' : 'Pick for me'}
            </button>
            <button
              type="button"
              className={`${quietButton} gap-1.5`}
              onClick={() => onChange({ ...open, mode: 'choose' })}
            >
              <ListChecks className="size-4" aria-hidden="true" />
              Change food
            </button>
            {food && (
              <button
                type="button"
                className={`${quietButton} gap-1.5`}
                onClick={() => onChange({ ...open, mode: 'edit' })}
              >
                <Pencil className="size-4" aria-hidden="true" />
                Edit recipe
              </button>
            )}
            {food && (
              <button
                type="button"
                className={`${quietButton} gap-1.5`}
                disabled={pending}
                onClick={() => setSlot({ food: null })}
              >
                <X className="size-4" aria-hidden="true" />
                Leave empty
              </button>
            )}
          </div>
        </div>
      )}

      {open && open.mode === 'choose' && (
        <div className="space-y-5">
          <p className="text-sm text-slate-600">{when}</p>
          <form
            aria-label="Type a food"
            className="flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              const name = typed.trim()
              if (!name) return
              if (/[|;]/.test(name)) return setTypedError("A food can't contain | or ;")
              setTypedError(undefined)
              setSlot({ name })
            }}
          >
            <Field label="Any other food" error={typedError} className="min-w-48 flex-1">
              <input
                className={inputClass}
                value={typed}
                maxLength={60}
                autoComplete="off"
                placeholder="e.g. Fish and fries"
                aria-invalid={!!typedError}
                onChange={(e) => setTyped(e.target.value)}
              />
            </Field>
            <button type="submit" className={primaryButton} disabled={pending || !typed.trim()}>
              <Plus className="size-4" aria-hidden="true" />
              Use it
            </button>
          </form>
          <FoodChoices
            title="My foods"
            items={mine.map((f) => ({ key: f.id, name: f.name, calories: f.calories }))}
            current={food?.name}
            disabled={pending}
            onPick={(item) => setSlot({ food: item.key })}
          />
          <FoodChoices
            title="Common foods"
            items={starters.map((f) => ({ key: f.name, name: f.name, calories: f.calories }))}
            current={food?.name}
            disabled={pending}
            onPick={(item) => setSlot({ name: item.name })}
          />
          {actions.setSlot.isError && (
            <p role="alert" className="rounded-2xl bg-rose-50 px-4 py-3 text-sm text-rose-800">
              {actions.setSlot.error.message}
            </p>
          )}
          <p className="text-xs text-slate-500">
            A new food is added to your foods for {open.meal}; add its recipe with Edit recipe.
          </p>
          <button
            type="button"
            className={quietButton}
            onClick={() => onChange({ ...open, mode: 'view' })}
          >
            Back
          </button>
        </div>
      )}

      {open && open.mode === 'edit' && food && (
        <FoodForm
          initial={food}
          onSave={async (body) => {
            await actions.updateFood.mutateAsync({ id: food.id, body })
            onChange({ ...open, mode: 'view' })
          }}
          onCancel={() => onChange({ ...open, mode: 'view' })}
        />
      )}
    </Sheet>
  )
}
