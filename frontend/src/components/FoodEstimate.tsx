import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { del, postJson, type FoodDraft, type HealthReading } from '../api/client'
import { inputClass, primaryButton, quietButton } from '../forms/FormParts'

type Item = { name: string; portion: string; kcal: string }
const MEALS = ['breakfast', 'lunch', 'dinner', 'snack']

/** The frontier model's calorie estimate (from a food photo, or a meal said in words), to
 * check and correct; only "Log" saves it. The total is added up here, not taken from the model. */
export default function FoodEstimate({ draft, onDone }: { draft: FoodDraft; onDone?: () => void }) {
  const qc = useQueryClient()
  const [items, setItems] = useState<Item[]>(() =>
    draft.items.map((i) => ({ name: i.name, portion: i.portion, kcal: String(i.kcal) })),
  )
  const [meal, setMeal] = useState(draft.meal)
  const [done, setDone] = useState<{ text: string; saved: boolean } | null>(null)
  const save = useMutation({
    mutationFn: () =>
      postJson<HealthReading>(`/api/wellness/food-photo/${draft.id}/save`, {
        person: draft.person,
        meal,
        items: items
          .filter((i) => i.name.trim())
          .map((i) => ({ name: i.name.trim(), portion: i.portion, kcal: Number(i.kcal) || 0 })),
      }),
    onSuccess: () => {
      setDone({ text: `✓ Logged ${total} kcal (${meal}) for ${draft.person}.`, saved: true })
      qc.invalidateQueries({ queryKey: ['wellness'] })
      onDone?.()
    },
  })
  const total = items.reduce((sum, i) => sum + (Number(i.kcal) || 0), 0)
  const edit = (n: number, field: keyof Item, value: string) =>
    setItems(items.map((it, i) => (i === n ? { ...it, [field]: value } : it)))

  if (done)
    return (
      <p className={`text-sm ${done.saved ? 'text-emerald-800' : 'text-slate-500'}`}>{done.text}</p>
    )
  return (
    <div
      role="group"
      aria-label={`Calorie estimate for ${draft.person}`}
      className="space-y-2 rounded-xl bg-slate-900/[0.03] p-3 text-sm"
    >
      <p className="font-medium">About {total} kcal: check and correct, then log it</p>
      {draft.note && <p className="text-amber-800">⚠ {draft.note}</p>}
      <select
        className={inputClass}
        value={meal}
        onChange={(e) => setMeal(e.target.value)}
        aria-label="Meal"
      >
        {MEALS.map((m) => (
          <option key={m} value={m}>
            {m}
          </option>
        ))}
      </select>
      <ul className="space-y-1">
        {items.map((it, n) => (
          <li key={n} className="flex flex-wrap gap-2">
            <input
              className={`${inputClass} min-w-32 flex-1`}
              value={it.name}
              onChange={(e) => edit(n, 'name', e.target.value)}
              aria-label={`Food ${n + 1}`}
            />
            <input
              className={`${inputClass} w-28`}
              value={it.portion}
              onChange={(e) => edit(n, 'portion', e.target.value)}
              aria-label={`Portion ${n + 1}`}
            />
            <input
              className={`${inputClass} w-20`}
              inputMode="numeric"
              value={it.kcal}
              onChange={(e) => edit(n, 'kcal', e.target.value.replace(/[^\d]/g, ''))}
              aria-label={`kcal ${n + 1}`}
            />
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className={primaryButton}
          disabled={save.isPending || total <= 0}
          onClick={() => save.mutate()}
        >
          Log {total} kcal
        </button>
        <button
          type="button"
          className={quietButton}
          onClick={() => {
            del(`/api/wellness/food-photo/${draft.id}`).catch(() => undefined)
            setDone({ text: 'Cancelled: nothing was logged.', saved: false })
            onDone?.()
          }}
        >
          Cancel
        </button>
      </div>
      {save.isError && (
        <p role="alert" className="text-rose-800">
          {save.error.message}
        </p>
      )}
    </div>
  )
}
