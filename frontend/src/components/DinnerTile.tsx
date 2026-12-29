import { Flame, UtensilsCrossed } from 'lucide-react'
import { Link } from 'react-router'
import type { Dinner } from '../api/client'
import { dayCalories, MEALS, useFood } from '../food'
import { useSuggestDinner } from '../hooks/useBriefing'
import Tile, { Empty } from './Tile'

/**
 * "Food today": breakfast, lunch and dinner from the week plan (FOOD.md). Without foods, or
 * on a Pi without the Food tab yet, the dinner idea from the morning briefing as before.
 */
export default function DinnerTile({ dinner, today }: { dinner: Dinner | null; today: string }) {
  const food = useFood()
  const data = food.data
  const day = data?.week.days.find((d) => d.date === today)
  const planned = data && day && MEALS.some((m) => day[m.value])

  if (!planned) return <DinnerIdea dinner={dinner} />
  const name = (id: string | null | undefined) => data.foods.find((f) => f.id === id)?.name
  return (
    <Tile
      title="Food today"
      icon={UtensilsCrossed}
      badge={
        <Link
          to="/food"
          className="rounded-full px-3 py-1 text-xs font-medium text-sky-700 hover:bg-sky-500/10"
        >
          Week plan
        </Link>
      }
    >
      <dl className="space-y-2.5">
        {MEALS.map((m) => (
          <div key={m.value} className="flex items-baseline justify-between gap-3">
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
              {m.label}
            </dt>
            <dd className="min-w-0 text-right">
              <Link to="/food" className="text-[15px] text-slate-900 hover:text-sky-800">
                {name(day[m.value]) ?? <span className="italic text-slate-400">Nothing yet</span>}
              </Link>
            </dd>
          </div>
        ))}
      </dl>
      {day.calories != null && (
        <p className="figure mt-4 flex items-center gap-1.5 text-sm text-slate-600">
          <Flame className="size-4 text-amber-600" aria-hidden="true" />
          {dayCalories(day, data.calories)}
        </p>
      )}
    </Tile>
  )
}

function DinnerIdea({ dinner }: { dinner: Dinner | null }) {
  const another = useSuggestDinner()
  const shown = another.data ?? dinner
  return (
    <Tile title="Dinner" icon={UtensilsCrossed}>
      {shown ? <p className="text-lg">{shown.idea}</p> : <Empty>No dinner idea yet.</Empty>}
      <button
        type="button"
        onClick={() => another.mutate()}
        disabled={another.isPending}
        className="mt-3 rounded-lg border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-50"
      >
        Suggest another
      </button>
      {another.isError && (
        <p role="alert" className="mt-2 text-sm text-rose-700">
          {another.error.message}
        </p>
      )}
    </Tile>
  )
}
