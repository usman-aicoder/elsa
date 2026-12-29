import { useId, useState, type FormEvent } from 'react'
import type { Meal } from '../api/client'
import { MEALS, useFood } from '../food'
import { useSubmit } from '../hooks/useSubmit'
import { Field, FormActions, inputClass } from './FormParts'

export type MealDraft = { date: string; meal: Meal; food: string }

type Props = {
  draft: MealDraft
  onSave: (meal: MealDraft) => Promise<unknown>
  onCancel?: () => void
}

/** The chat card for "pasta for dinner on Friday": day, meal and food, all editable. */
export default function MealCardForm({ draft, onSave, onCancel }: Props) {
  const [date, setDate] = useState(draft.date)
  const [meal, setMeal] = useState<Meal>(draft.meal)
  const [food, setFood] = useState(draft.food)
  const [problem, setProblem] = useState<string>()
  const { saving, error, run } = useSubmit()
  const foods = useFood().data?.foods ?? []
  const listId = useId()

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    const name = food.trim()
    if (!name) return setProblem('Write a food')
    if (/[|;]/.test(name)) return setProblem("A food can't contain | or ;")
    if (!date) return setProblem('Choose a day')
    setProblem(undefined)
    await run(() => onSave({ date, meal, food: name }))
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Plan a meal" className="grid grid-cols-2 gap-3">
      <Field label="Day">
        <input
          type="date"
          className={inputClass}
          value={date}
          onChange={(e) => setDate(e.target.value)}
        />
      </Field>
      <Field label="Meal">
        <select
          className={`${inputClass} field-select`}
          value={meal}
          onChange={(e) => setMeal(e.target.value as Meal)}
        >
          {MEALS.map((m) => (
            <option key={m.value} value={m.value}>
              {m.label}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Food" error={problem} className="col-span-2">
        <input
          className={inputClass}
          value={food}
          maxLength={60}
          list={listId}
          autoComplete="off"
          aria-invalid={!!problem}
          onChange={(e) => setFood(e.target.value)}
        />
      </Field>
      <datalist id={listId}>
        {foods.map((f) => (
          <option key={f.id} value={f.name} />
        ))}
      </datalist>
      <FormActions saving={saving} error={error} onCancel={onCancel} label="Save" />
    </form>
  )
}
