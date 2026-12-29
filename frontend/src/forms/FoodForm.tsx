import { useState, type FormEvent } from 'react'
import type { Food, FoodIn, Meal } from '../api/client'
import { MEALS } from '../food'
import { useSubmit } from '../hooks/useSubmit'
import { Field, FormActions, inputClass, ToggleChip } from './FormParts'
import type { Errors } from './validate'

type Props = {
  onSave: (body: FoodIn) => Promise<unknown>
  initial?: Food
  /** Meals ticked for a new food (e.g. "Add food" from the dinner list). */
  defaultMeals?: Meal[]
  onCancel?: () => void
}

const lines = (text: string) =>
  text
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)

/** Name, meals, calories, and the recipe as one ingredient / one step per line. */
export default function FoodForm({ onSave, initial, defaultMeals = [], onCancel }: Props) {
  const [name, setName] = useState(initial?.name ?? '')
  const [meals, setMeals] = useState<Meal[]>(initial?.meals ?? defaultMeals)
  const [calories, setCalories] = useState(
    initial?.calories != null ? String(initial.calories) : '',
  )
  const [ingredients, setIngredients] = useState(initial?.ingredients.join('\n') ?? '')
  const [steps, setSteps] = useState(initial?.steps.join('\n') ?? '')
  const [errors, setErrors] = useState<Errors>({})
  const { saving, error, run } = useSubmit()

  function validate(): Errors {
    const found: Errors = {}
    if (!name.trim()) found.name = 'Write a name'
    else if (/[|]/.test(name)) found.name = "A name can't contain |"
    if (meals.length === 0) found.meals = 'Choose at least one meal'
    const n = Number(calories)
    if (calories.trim() && (!Number.isInteger(n) || n < 0 || n > 3000))
      found.calories = 'A whole number from 0 to 3000'
    if (/[|;]/.test(ingredients)) found.ingredients = "Ingredients can't contain | or ;"
    else if (lines(ingredients).length > 20) found.ingredients = 'At most 20 ingredients'
    if (/[|;]/.test(steps)) found.steps = "Steps can't contain | or ;"
    else if (lines(steps).length > 15) found.steps = 'At most 15 steps'
    return found
  }

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    const found = validate()
    setErrors(found)
    if (Object.keys(found).length > 0) return
    const body: FoodIn = {
      name: name.trim(),
      meals,
      calories: calories.trim() ? Number(calories) : null,
      ingredients: lines(ingredients),
      steps: lines(steps),
    }
    if ((await run(() => onSave(body))) && !initial) {
      setName('')
      setCalories('')
      setIngredients('')
      setSteps('')
    }
  }

  const toggle = (meal: Meal, on: boolean) =>
    setMeals((now) => (on ? [...now, meal] : now.filter((m) => m !== meal)))

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label={initial ? `Edit ${initial.name}` : 'Add food'}
      className="grid grid-cols-2 gap-x-3 gap-y-4"
    >
      <Field label="Name" error={errors.name} className="col-span-2 sm:col-span-1">
        <input
          className={inputClass}
          value={name}
          maxLength={60}
          autoComplete="off"
          aria-invalid={!!errors.name}
          onChange={(e) => setName(e.target.value)}
        />
      </Field>
      <Field
        label="Calories per serving"
        error={errors.calories}
        className="col-span-2 sm:col-span-1"
      >
        <input
          type="number"
          inputMode="numeric"
          min={0}
          max={3000}
          placeholder="e.g. 450"
          className={inputClass}
          value={calories}
          aria-invalid={!!errors.calories}
          onChange={(e) => setCalories(e.target.value)}
        />
      </Field>

      <fieldset className="col-span-2">
        <legend className="mb-1.5 px-1 text-[13px] font-medium text-slate-700">Eaten for</legend>
        <div className="flex flex-wrap gap-2">
          {MEALS.map((m) => (
            <ToggleChip
              key={m.value}
              label={m.label}
              checked={meals.includes(m.value)}
              onChange={(on) => toggle(m.value, on)}
            />
          ))}
        </div>
        {errors.meals && (
          <p role="alert" className="mt-1.5 px-1 text-xs text-rose-700">
            {errors.meals}
          </p>
        )}
      </fieldset>

      <Field label="Ingredients, one per line" error={errors.ingredients} className="col-span-2">
        <textarea
          rows={4}
          className={inputClass}
          value={ingredients}
          placeholder={'Rolled oats, 1 dl\nMilk, 2.5 dl'}
          aria-invalid={!!errors.ingredients}
          onChange={(e) => setIngredients(e.target.value)}
        />
      </Field>
      <Field label="Steps, one per line" error={errors.steps} className="col-span-2">
        <textarea
          rows={4}
          className={inputClass}
          value={steps}
          placeholder={'Bring the milk to a boil\nStir in the oats'}
          aria-invalid={!!errors.steps}
          onChange={(e) => setSteps(e.target.value)}
        />
      </Field>

      <div className="col-span-2">
        <FormActions
          saving={saving}
          error={error}
          onCancel={onCancel}
          label={initial ? 'Save' : 'Add food'}
        />
      </div>
    </form>
  )
}
