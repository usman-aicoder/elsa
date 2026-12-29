import { useState, type FormEvent, type ReactNode } from 'react'
import type { Expense, ExpenseIn } from '../api/client'
import { useSubmit } from '../hooks/useSubmit'
import { Field, FormActions, inputClass } from './FormParts'
import { validateExpense, type Errors, type ExpenseValues } from './validate'

type Props = {
  initial?: Expense
  draft?: Partial<ExpenseValues>
  defaultDate: string
  categories: string[]
  currency: string
  onSave: (body: ExpenseIn) => Promise<unknown>
  onCancel?: () => void
  /** Something to show under the fields (the optional receipt). */
  extra?: ReactNode
  /** Fields left empty: Save calls this instead of complaining (a receipt fills them in). */
  onEmpty?: () => void
}

function fromExpense(x: Expense | undefined, defaultDate: string): ExpenseValues {
  return {
    date: x?.date ?? defaultDate,
    amount: x ? String(Number(x.amount)) : '',
    category: x?.category ?? '',
    note: x?.note ?? '',
  }
}

export default function ExpenseForm(props: Props) {
  const { initial, draft, defaultDate, categories, currency, onSave, onCancel, extra, onEmpty } =
    props
  const [v, setV] = useState(() => ({ ...fromExpense(initial, defaultDate), ...draft }))
  const [errors, setErrors] = useState<Errors>({})
  const { saving, error, run } = useSubmit()
  const set = (patch: Partial<ExpenseValues>) => setV((old) => ({ ...old, ...patch }))

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    if (onEmpty && !v.amount.trim() && !v.category) return onEmpty()
    const found = validateExpense(v, categories)
    setErrors(found)
    if (Object.keys(found).length > 0) return
    const ok = await run(() =>
      onSave({
        date: v.date,
        amount: v.amount.trim().replace(',', '.'),
        category: v.category,
        note: v.note.trim(),
      }),
    )
    if (ok && !initial) setV({ ...fromExpense(undefined, v.date), category: v.category })
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label={initial ? 'Edit expense' : 'Add expense'}
      className="grid grid-cols-2 gap-x-3 gap-y-4 @xl:grid-cols-4"
    >
      <Field label={`Amount (${currency})`} error={errors.amount}>
        <input
          inputMode="decimal"
          className={inputClass}
          value={v.amount}
          aria-invalid={!!errors.amount}
          onChange={(e) => set({ amount: e.target.value })}
        />
      </Field>
      <Field label="Category" error={errors.category}>
        <select
          className={`${inputClass} field-select`}
          value={v.category}
          aria-invalid={!!errors.category}
          onChange={(e) => set({ category: e.target.value })}
        >
          <option value="">Choose…</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Date" error={errors.date}>
        <input
          type="date"
          className={inputClass}
          value={v.date}
          aria-invalid={!!errors.date}
          onChange={(e) => set({ date: e.target.value })}
        />
      </Field>
      <Field label="Note (optional)" error={errors.note}>
        <input
          className={inputClass}
          value={v.note}
          aria-invalid={!!errors.note}
          onChange={(e) => set({ note: e.target.value })}
        />
      </Field>
      {extra && <div className="col-span-2 @xl:col-span-4">{extra}</div>}
      <FormActions saving={saving} error={error} onCancel={onCancel} />
    </form>
  )
}
