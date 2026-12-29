import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router'
import type { Meal, Profile } from '../api/client'
import { MEALS, useFood, useFoodActions, useFoodLibrary } from '../food'
import { Field, inputClass, ToggleChip } from '../forms/FormParts'
import type { Errors } from '../forms/validate'
import { useSaveProfile } from '../hooks/useProfile'
import { useToday } from '../hooks/useToday'
import {
  checkBudget,
  checkDates,
  checkFamily,
  checkNotes,
  emptyDate,
  emptyFamily,
  fromProfile,
  toProfile,
  type Draft,
} from '../onboarding/draft'

const STEPS = ['Welcome', 'Family', 'Budget', 'Important dates', 'Notes', 'Food', 'Check and save']
const FOOD_STEP = 5

type FoodPick = { name: string; meals?: Meal[] }
const RELATIONS = ['me', 'partner', 'wife', 'husband', 'son', 'daughter', 'mother', 'father',
  'sister', 'brother', 'grandmother', 'grandfather'] // prettier-ignore
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
  'September', 'October', 'November', 'December'] // prettier-ignore

type Props = { profile?: Profile; firstTime: boolean }

/** First-time questions; also the place to change the answers later (/welcome). */
export default function Onboarding({ profile, firstTime }: Props) {
  const [step, setStep] = useState(0)
  const [draft, setDraft] = useState<Draft>(() => fromProfile(profile))
  const [errors, setErrors] = useState<Errors>({})
  const [foods, setFoods] = useState<FoodPick[]>([])
  const foodActions = useFoodActions()
  const heading = useRef<HTMLHeadingElement>(null)
  const save = useSaveProfile()
  const navigate = useNavigate()
  const { currency } = useToday()
  const last = STEPS.length - 1

  useEffect(() => heading.current?.focus(), [step]) // screen readers hear the new step

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) =>
    setDraft((d) => ({ ...d, [key]: value }))

  function check(): Errors {
    if (step === 1) return checkFamily(draft.family)
    if (step === 2) return checkBudget(draft.budget)
    if (step === 3) return checkDates(draft.dates)
    if (step === 4) return checkNotes(draft.notes)
    return {}
  }

  function next() {
    const found = check()
    setErrors(found)
    if (Object.keys(found).length === 0) setStep((s) => s + 1)
  }

  function skip() {
    const cleared: Partial<Draft> =
      step === 1
        ? { family: [emptyFamily()] }
        : step === 2
          ? { budget: '' }
          : step === 3
            ? { dates: [emptyDate()] }
            : step === 4
              ? { notes: '' }
              : {}
    if (step === FOOD_STEP) setFoods([])
    setDraft((d) => ({ ...d, ...cleared }))
    setErrors({})
    setStep((s) => s + 1)
  }

  function finish() {
    save.mutate(toProfile(draft), {
      onSuccess: async () => {
        if (foods.length > 0) {
          try {
            await foodActions.setup.mutateAsync(foods) // then Elsa plans the week
          } catch {
            // an older Pi without Food: the rest is saved; foods can be added later
          }
        }
        navigate('/')
      },
    })
  }

  const summary = toProfile(draft)

  return (
    <main className="mx-auto max-w-lg">
      <div className="surface rounded-[1.75rem] p-5 sm:p-6">
        <p className="mb-1 text-xs text-slate-500">
          {step > 0 && step < last && `Step ${step} of ${last - 1}`}
        </p>
        <ol aria-hidden="true" className="mb-4 flex gap-1">
          {STEPS.map((s, i) => (
            <li
              key={s}
              className={`h-1 flex-1 rounded ${i <= step ? 'bg-sky-600' : 'bg-slate-200'}`}
            />
          ))}
        </ol>
        <h2 ref={heading} tabIndex={-1} className="mb-3 text-xl font-semibold outline-none">
          {step === 0 ? (firstTime ? 'Welcome to Elsa' : 'Your answers') : STEPS[step]}
        </h2>

        {step === 0 && (
          <div className="space-y-2 text-sm text-slate-600">
            <p>
              {firstTime
                ? 'A few questions so Elsa knows your family, your budget, the dates that matter and the food you eat. '
                : 'Change anything you told Elsa. '}
              Every step can be skipped and changed later on the Settings page.
            </p>
            <p>
              Your answers stay on the Pi. Elsa uses them to remind you of birthdays and important
              dates, to show your budget, and to answer questions.
            </p>
          </div>
        )}

        {step === 1 && (
          <Step hint="Who lives with you, or who should Elsa know about? Birthdays become reminders.">
            {draft.family.map((row, i) => (
              <Row
                key={i}
                label={`Person ${i + 1}`}
                onRemove={
                  draft.family.length > 1
                    ? () =>
                        set(
                          'family',
                          draft.family.filter((_, j) => j !== i),
                        )
                    : undefined
                }
              >
                <Field label="Name" error={errors[`family.${i}.name`]}>
                  <input
                    className={inputClass}
                    value={row.name}
                    aria-invalid={!!errors[`family.${i}.name`]}
                    onChange={(e) =>
                      set('family', update(draft.family, i, { name: e.target.value }))
                    }
                  />
                </Field>
                <Field label="Relation (optional)" error={errors[`family.${i}.relation`]}>
                  <input
                    className={inputClass}
                    list="relations"
                    value={row.relation}
                    onChange={(e) =>
                      set('family', update(draft.family, i, { relation: e.target.value }))
                    }
                  />
                </Field>
                <Field label="Birthday (optional)" error={errors[`family.${i}.birthday`]}>
                  <input
                    type="date"
                    className={inputClass}
                    value={row.birthday}
                    aria-invalid={!!errors[`family.${i}.birthday`]}
                    onChange={(e) =>
                      set('family', update(draft.family, i, { birthday: e.target.value }))
                    }
                  />
                </Field>
              </Row>
            ))}
            <datalist id="relations">
              {RELATIONS.map((r) => (
                <option key={r} value={r} />
              ))}
            </datalist>
            <AddButton onClick={() => set('family', [...draft.family, emptyFamily()])}>
              Add a person
            </AddButton>
          </Step>
        )}

        {step === 2 && (
          <Step hint="How much do you want to spend in a month? The Expenses tab shows what is left.">
            <Field label={`Monthly budget (${currency})`} error={errors.budget}>
              <input
                type="number"
                inputMode="decimal"
                min="0"
                step="0.01"
                className={inputClass}
                value={draft.budget}
                aria-invalid={!!errors.budget}
                onChange={(e) => set('budget', e.target.value)}
              />
            </Field>
          </Step>
        )}

        {step === 3 && (
          <Step hint="Anniversaries, name days, bills that come once a year. They come back every year.">
            {draft.dates.map((row, i) => (
              <Row
                key={i}
                label={`Date ${i + 1}`}
                onRemove={
                  draft.dates.length > 1
                    ? () =>
                        set(
                          'dates',
                          draft.dates.filter((_, j) => j !== i),
                        )
                    : undefined
                }
              >
                <Field label="What is it?" error={errors[`dates.${i}.label`]}>
                  <input
                    className={inputClass}
                    placeholder="Wedding anniversary"
                    value={row.label}
                    aria-invalid={!!errors[`dates.${i}.label`]}
                    onChange={(e) =>
                      set('dates', update(draft.dates, i, { label: e.target.value }))
                    }
                  />
                </Field>
                <div className="grid grid-cols-[1fr_5rem] gap-2">
                  <Field label="Month" error={errors[`dates.${i}.day`]}>
                    <select
                      className={`${inputClass} field-select`}
                      value={row.month}
                      aria-invalid={!!errors[`dates.${i}.day`]}
                      onChange={(e) =>
                        set('dates', update(draft.dates, i, { month: e.target.value }))
                      }
                    >
                      <option value="">Month</option>
                      {MONTHS.map((m, n) => (
                        <option key={m} value={n + 1}>
                          {m}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Day">
                    <input
                      type="number"
                      inputMode="numeric"
                      min="1"
                      max="31"
                      className={inputClass}
                      value={row.day}
                      onChange={(e) =>
                        set('dates', update(draft.dates, i, { day: e.target.value }))
                      }
                    />
                  </Field>
                </div>
                <Field label="Year it started (optional)" error={errors[`dates.${i}.year`]}>
                  <input
                    type="number"
                    inputMode="numeric"
                    placeholder="2015"
                    className={inputClass}
                    value={row.year}
                    aria-invalid={!!errors[`dates.${i}.year`]}
                    onChange={(e) => set('dates', update(draft.dates, i, { year: e.target.value }))}
                  />
                </Field>
              </Row>
            ))}
            <AddButton onClick={() => set('dates', [...draft.dates, emptyDate()])}>
              Add a date
            </AddButton>
          </Step>
        )}

        {step === 4 && (
          <Step hint="Anything Elsa should know when answering: allergies, routines, the school's name. One per line.">
            <Field label="Notes" error={errors.notes}>
              <textarea
                rows={6}
                className={inputClass}
                placeholder={'We eat vegetarian on Mondays\nAdam has football on Tuesdays'}
                value={draft.notes}
                aria-invalid={!!errors.notes}
                onChange={(e) => set('notes', e.target.value)}
              />
            </Field>
          </Step>
        )}

        {step === FOOD_STEP && <FoodStep picked={foods} onChange={setFoods} />}

        {step === last && (
          <dl className="space-y-3 text-sm">
            <Summary title="Family" empty={summary.family.length === 0}>
              {summary.family.map((f) => (
                <li key={f.name}>
                  {f.name}
                  {f.relation && <span className="text-slate-500"> · {f.relation}</span>}
                  {f.birthday && <span className="text-slate-500"> · born {f.birthday}</span>}
                </li>
              ))}
            </Summary>
            <Summary title="Monthly budget" empty={!summary.monthly_budget}>
              <li>
                {summary.monthly_budget} {currency}
              </li>
            </Summary>
            <Summary title="Important dates" empty={summary.important_dates.length === 0}>
              {summary.important_dates.map((d) => (
                <li key={d.label}>
                  {d.label}
                  <span className="text-slate-500">
                    {' '}
                    · {d.day} {MONTHS[d.month - 1]}
                    {d.year ? ` (since ${d.year})` : ''}
                  </span>
                </li>
              ))}
            </Summary>
            <Summary title="Notes" empty={summary.notes.length === 0}>
              {summary.notes.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </Summary>
            <Summary title="Food" empty={foods.length === 0}>
              {foods.map((f) => (
                <li key={f.name}>
                  {f.name}
                  {f.meals && <span className="text-slate-500"> · {f.meals.join(', ')}</span>}
                </li>
              ))}
            </Summary>
          </dl>
        )}

        {save.isError && (
          <p role="alert" className="mt-4 rounded-lg bg-rose-50 p-2 text-sm text-rose-800">
            {save.error.message}
          </p>
        )}

        <div className="mt-5 flex flex-wrap items-center gap-2">
          {step > 0 && (
            <button
              type="button"
              onClick={() => {
                setErrors({})
                setStep((s) => s - 1)
              }}
              className="rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100"
            >
              Back
            </button>
          )}
          <span className="flex-1" />
          {firstTime && step > 0 && step < last && (
            <button
              type="button"
              onClick={skip}
              className="rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100"
            >
              Skip
            </button>
          )}
          {step < last ? (
            <button
              type="button"
              onClick={step === 0 ? () => setStep(1) : next}
              className="rounded-lg bg-sky-700 px-4 py-2 text-sm font-medium text-white hover:bg-sky-800"
            >
              {step === 0 ? (firstTime ? "Let's start" : 'Start') : 'Next'}
            </button>
          ) : (
            <button
              type="button"
              onClick={finish}
              disabled={save.isPending}
              className="rounded-lg bg-sky-700 px-4 py-2 text-sm font-medium text-white hover:bg-sky-800 disabled:opacity-50"
            >
              {save.isPending ? 'Saving…' : 'Save'}
            </button>
          )}
        </div>
      </div>
    </main>
  )
}

/** "What do you usually eat?": common foods to tap, and your own. Elsa plans from them. */
function FoodStep({ picked, onChange }: { picked: FoodPick[]; onChange: (f: FoodPick[]) => void }) {
  const library = useFoodLibrary()
  const mine = useFood()
  const [name, setName] = useState('')
  const [meal, setMeal] = useState<Meal>('dinner')
  const have = new Set(mine.data?.foods.map((f) => f.name.toLowerCase()))
  const isPicked = (n: string) => picked.some((p) => p.name.toLowerCase() === n.toLowerCase())
  const toggle = (n: string, on: boolean) =>
    onChange(on ? [...picked, { name: n }] : picked.filter((p) => p.name !== n))
  const own = picked.filter((p) => p.meals)

  if (library.isError) {
    return (
      <p className="text-sm text-slate-600">
        Food needs the latest Elsa on the Pi; skip this step for now.
      </p>
    )
  }
  return (
    <Step hint="What do you usually eat? Tap the foods you often have. Elsa plans breakfast, lunch and dinner for the week from them, and you can change them any time in Settings → Food.">
      {have.size > 0 && (
        <p className="text-xs text-slate-500">{have.size} foods are already in your list.</p>
      )}
      {MEALS.map((m) => {
        const group = (library.data ?? []).filter(
          (f) => f.meals[0] === m.value && !have.has(f.name.toLowerCase()),
        )
        if (group.length === 0) return null
        return (
          <fieldset key={m.value}>
            <legend className="mb-1.5 text-xs font-medium uppercase tracking-wide text-slate-500">
              {m.label}
            </legend>
            <div className="flex flex-wrap gap-2">
              {group.map((f) => (
                <ToggleChip
                  key={f.name}
                  label={f.name}
                  checked={isPicked(f.name)}
                  onChange={(on) => toggle(f.name, on)}
                />
              ))}
            </div>
          </fieldset>
        )
      })}
      <form
        aria-label="Add your own food"
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          const n = name.trim().replace(/[|;]/g, '')
          if (!n || isPicked(n)) return
          onChange([...picked, { name: n.slice(0, 60), meals: [meal] }])
          setName('')
        }}
      >
        <Field label="Something else you eat" className="min-w-40 flex-1">
          <input
            className={inputClass}
            value={name}
            maxLength={60}
            placeholder="e.g. Nihari"
            onChange={(e) => setName(e.target.value)}
          />
        </Field>
        <Field label="For" className="w-36">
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
        <button
          type="submit"
          className="min-h-12 rounded-2xl border border-slate-900/10 px-4 text-sm font-medium text-slate-700 hover:bg-slate-900/5"
        >
          Add
        </button>
      </form>
      {own.length > 0 && (
        <ul aria-label="Your own foods" className="flex flex-wrap gap-2">
          {own.map((f) => (
            <li key={f.name}>
              <ToggleChip
                label={`${f.name} (${f.meals![0]})`}
                checked
                onChange={() => toggle(f.name, false)}
              />
            </li>
          ))}
        </ul>
      )}
    </Step>
  )
}

function update<T>(rows: T[], i: number, change: Partial<T>): T[] {
  return rows.map((r, j) => (j === i ? { ...r, ...change } : r))
}

function Step({ hint, children }: { hint: string; children: ReactNode }) {
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">{hint}</p>
      {children}
    </div>
  )
}

function Row(props: { label: string; onRemove?: () => void; children: ReactNode }) {
  return (
    <fieldset className="relative space-y-2 rounded-lg border border-slate-200 p-3">
      <legend className="float-left mb-1 text-xs font-medium text-slate-500">{props.label}</legend>
      {props.onRemove && (
        <button
          type="button"
          onClick={props.onRemove}
          aria-label={`Remove ${props.label.toLowerCase()}`}
          className="absolute right-2 top-2 rounded px-2 py-0.5 text-xs text-rose-700 hover:bg-rose-50"
        >
          Remove
        </button>
      )}
      <div className="clear-left space-y-2">{props.children}</div>
    </fieldset>
  )
}

function AddButton({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="rounded-lg border border-dashed border-slate-300 px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-50"
    >
      + {children}
    </button>
  )
}

function Summary(props: { title: string; empty: boolean; children: ReactNode }) {
  return (
    <div>
      <dt className="font-medium">{props.title}</dt>
      <dd>
        {props.empty ? (
          <span className="text-slate-400">Skipped</span>
        ) : (
          <ul className="space-y-0.5">{props.children}</ul>
        )}
      </dd>
    </div>
  )
}
