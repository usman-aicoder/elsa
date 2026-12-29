import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Sparkles } from 'lucide-react'
import { del, postJson, type FoodOut, type PlanProposal } from '../api/client'
import { useFrontier } from '../hooks/useFrontier'

const MEALS = ['breakfast', 'lunch', 'dinner'] as const

/** Food page: the frontier model proposes a healthy desi and western week from the family's
 *  dishes. Shown first; nothing changes until "Use this plan". Only when its switch is on. */
export default function FrontierWeekPlan({ week }: { week: string }) {
  const frontier = useFrontier()
  const qc = useQueryClient()
  const propose = useMutation({
    mutationFn: () => postJson<PlanProposal>('/api/food/plan/frontier', { week }),
  })
  const accept = useMutation({
    mutationFn: (id: string) => postJson<FoodOut>(`/api/food/plan/frontier/${id}/accept`, {}),
    onSuccess: () => {
      propose.reset()
      qc.invalidateQueries({ queryKey: ['food'] })
      qc.invalidateQueries({ queryKey: ['briefing'] })
      qc.invalidateQueries({ queryKey: ['grocery'] })
    },
  })
  if (!frontier.data?.food_plan) return null
  const plan = propose.data
  const fresh = new Set(plan?.new_foods.map((f) => f.name) ?? [])

  return (
    <section aria-label="Plan with the frontier model" className="surface mb-5 rounded-2xl p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-700">
          Let the frontier model plan this week: healthy, a desi and western mix, mostly your own
          dishes, following the notes in your profile.
        </p>
        <button
          type="button"
          onClick={() => propose.mutate()}
          disabled={propose.isPending}
          className="inline-flex items-center gap-1.5 rounded-full bg-sky-700 px-4 py-2 text-sm font-medium text-white hover:bg-sky-800 disabled:opacity-60"
        >
          <Sparkles className="size-4" aria-hidden="true" />
          {propose.isPending ? 'Planning…' : plan ? 'Ask again' : 'Plan with the frontier model'}
        </button>
      </div>
      {propose.isError && (
        <p role="alert" className="mt-2 text-sm text-rose-800">
          {propose.error.message}
        </p>
      )}
      {plan && (
        <div className="mt-3 space-y-2 text-sm">
          {plan.note && <p className="italic text-slate-600">{plan.note}</p>}
          <table className="w-full text-left">
            <thead>
              <tr className="text-slate-500">
                <th className="py-1 font-normal">Day</th>
                {MEALS.map((m) => (
                  <th key={m} className="py-1 font-normal capitalize">
                    {m}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {plan.days.map((d) => (
                <tr key={d.date} className="border-t border-slate-200 align-top">
                  <td className="py-1 pr-2 whitespace-nowrap">
                    {new Date(d.date + 'T12:00:00').toLocaleDateString('en-GB', {
                      weekday: 'short',
                      day: 'numeric',
                    })}
                  </td>
                  {MEALS.map((m) => (
                    <td key={m} className="py-1 pr-2">
                      {d[m] ?? <span className="text-slate-400">—</span>}
                      {d[m] && fresh.has(d[m]!) && (
                        <span className="ml-1 rounded-full bg-emerald-100 px-1.5 text-xs text-emerald-800">
                          new
                        </span>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {plan.new_foods.length > 0 && (
            <p className="text-slate-600">
              New dishes, added to your foods with their recipes:{' '}
              {plan.new_foods
                .map((f) => `${f.name}${f.calories ? ` (${f.calories} kcal)` : ''}`)
                .join(', ')}
            </p>
          )}
          {plan.dropped.length > 0 && (
            <ul className="list-inside list-disc text-amber-800">
              {plan.dropped.map((d) => (
                <li key={d}>Left out: {d}</li>
              ))}
            </ul>
          )}
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => accept.mutate(plan.id)}
              disabled={accept.isPending}
              className="rounded-lg bg-sky-700 px-4 py-2 font-medium text-white hover:bg-sky-800 disabled:opacity-60"
            >
              Use this plan
            </button>
            <button
              type="button"
              onClick={() => {
                del(`/api/food/plan/frontier/${plan.id}`).catch(() => undefined)
                propose.reset()
              }}
              className="rounded-lg px-4 py-2 text-slate-600 hover:bg-slate-100"
            >
              Discard
            </button>
          </div>
          {accept.isError && (
            <p role="alert" className="text-rose-800">
              {accept.error.message}
            </p>
          )}
        </div>
      )}
    </section>
  )
}
