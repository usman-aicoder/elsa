import { Plus } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useLocation } from 'react-router'
import type { Food } from '../api/client'
import { aboutKcal, MEALS, mealLabel, useFood, useFoodActions, useFoodLibrary } from '../food'
import FoodForm from '../forms/FoodForm'
import { ConfirmDelete, EditButton, inputClass, primaryButton } from '../forms/FormParts'
import { Section } from './ui/controls'

/** Settings → Food: the daily calorie target and the foods Elsa plans the week from. */
export default function FoodSettings() {
  const food = useFood()
  const library = useFoodLibrary()
  const actions = useFoodActions()
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<string>()
  const here = useRef<HTMLDivElement>(null)
  const { hash } = useLocation()

  useEffect(() => {
    if (hash === '#food' && food.data) here.current?.scrollIntoView({ block: 'start' })
  }, [hash, food.data])

  if (food.isError && /not found/i.test(food.error.message)) return null // an older Pi
  const data = food.data
  const mine = new Set(data?.foods.map((f) => f.name.toLowerCase()))
  const starters = (library.data ?? []).filter((f) => !mine.has(f.name.toLowerCase()))
  const firstMeal = (f: Food) => MEALS.findIndex((m) => f.meals.includes(m.value))
  const foods = [...(data?.foods ?? [])].sort(
    (a, b) => firstMeal(a) - firstMeal(b) || a.name.localeCompare(b.name),
  )
  const error = actions.setup.error ?? actions.removeFood.error

  return (
    <div ref={here} id="food" className="scroll-mt-28">
      <Section
        title="Food"
        description="The foods you usually eat. Elsa plans breakfast, lunch and dinner for the week from them, close to your daily calories."
      >
        {data && <Calories value={data.calories} />}

        <h3 className="pt-2 text-sm font-semibold text-slate-800">
          My foods <span className="font-normal text-slate-500">({foods.length})</span>
        </h3>
        {data && foods.length === 0 && (
          <p className="text-sm text-slate-600">No foods yet. Tap some below, or add your own.</p>
        )}
        <ul className="divide-y divide-slate-900/[0.06]">
          {foods.map((f) =>
            editing === f.id ? (
              <li key={f.id} className="py-3">
                <FoodForm
                  initial={f}
                  onSave={async (body) => {
                    await actions.updateFood.mutateAsync({ id: f.id, body })
                    setEditing(undefined)
                  }}
                  onCancel={() => setEditing(undefined)}
                />
              </li>
            ) : (
              <li key={f.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-900">{f.name}</p>
                  <p className="text-xs text-slate-500">
                    {f.meals.map(mealLabel).join(' · ')}
                    {f.calories != null && (
                      <span className="figure"> · {aboutKcal(f.calories)}</span>
                    )}
                    {f.steps.length === 0 && ' · no recipe yet'}
                  </p>
                </div>
                <EditButton what={f.name} onClick={() => setEditing(f.id)} />
                <ConfirmDelete what={f.name} onConfirm={() => actions.removeFood.mutate(f.id)} />
              </li>
            ),
          )}
        </ul>

        {adding ? (
          <div className="rounded-2xl border border-slate-900/10 p-4">
            <FoodForm
              onSave={(body) => actions.addFood.mutateAsync(body)}
              onCancel={() => setAdding(false)}
            />
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setAdding(true)}
            className="inline-flex items-center gap-1.5 rounded-full border border-dashed border-slate-900/20 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-900/5"
          >
            <Plus className="size-4" aria-hidden="true" />
            Add food
          </button>
        )}

        {starters.length > 0 && (
          <div className="space-y-3 pt-2">
            <h3 className="text-sm font-semibold text-slate-800">Common foods</h3>
            <p className="text-xs text-slate-500">Tap to add, with a recipe and rough calories.</p>
            {MEALS.map((m) => {
              const group = starters.filter((f) => f.meals[0] === m.value)
              if (group.length === 0) return null
              return (
                <div key={m.value}>
                  <p className="mb-1.5 text-xs font-medium uppercase tracking-wide text-slate-500">
                    {m.label}
                  </p>
                  <ul className="flex flex-wrap gap-2">
                    {group.map((f) => (
                      <li key={f.name}>
                        <button
                          type="button"
                          disabled={actions.setup.isPending}
                          onClick={() => actions.setup.mutate([{ name: f.name }])}
                          aria-label={`Add ${f.name}`}
                          className="inline-flex items-center gap-1 rounded-full border border-slate-900/10 bg-white/60 px-3 py-1.5 text-sm text-slate-700 transition hover:border-sky-500/40 hover:text-sky-800 disabled:opacity-50"
                        >
                          <Plus className="size-3.5" aria-hidden="true" />
                          {f.name}
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )
            })}
          </div>
        )}
        {error && (
          <p role="alert" className="text-sm text-rose-700">
            {error.message}
          </p>
        )}
      </Section>
    </div>
  )
}

function Calories({ value }: { value: number | null }) {
  const actions = useFoodActions()
  const [text, setText] = useState(value != null ? String(value) : '')
  const [problem, setProblem] = useState<string>()
  useEffect(() => setText(value != null ? String(value) : ''), [value])

  function submit(ev: FormEvent) {
    ev.preventDefault()
    const n = Number(text)
    if (text.trim() && (!Number.isInteger(n) || n < 1000 || n > 5000)) {
      setProblem('A whole number from 1000 to 5000, or empty for no target')
      return
    }
    setProblem(undefined)
    actions.setDiet.mutate(text.trim() ? n : null)
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Daily calories" className="space-y-1.5">
      <label className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <span className="text-sm font-medium text-slate-800">
          Calories per day
          <span className="block text-xs font-normal text-slate-500">Empty: no target</span>
        </span>
        <span className="flex items-center gap-2">
          <input
            type="number"
            inputMode="numeric"
            min={1000}
            max={5000}
            step={50}
            placeholder="e.g. 2000"
            value={text}
            aria-invalid={!!problem}
            onChange={(e) => setText(e.target.value)}
            className={`${inputClass} w-36`}
          />
          <button type="submit" className={primaryButton} disabled={actions.setDiet.isPending}>
            Save
          </button>
        </span>
      </label>
      {(problem || actions.setDiet.error) && (
        <p role="alert" className="text-xs text-rose-700">
          {problem ?? actions.setDiet.error?.message}
        </p>
      )}
      {actions.setDiet.isSuccess && !problem && (
        <p role="status" className="text-xs text-emerald-700">
          Saved
        </p>
      )}
    </form>
  )
}
