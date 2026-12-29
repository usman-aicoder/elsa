import { Plus, X } from 'lucide-react'
import { useMemo, useState, type FormEvent } from 'react'
import type { Expense, ReceiptCommitted, ReceiptDraft } from '../api/client'
import { Field, FormActions, inputClass } from '../forms/FormParts'
import { money } from '../format'
import { useReceiptsStatus, useRereadReceipt, useSaveReceipt } from '../hooks/useReceipts'
import { Switch } from './ui/controls'

type Row = { name: string; qty: string; amount: string; category: string }

type Props = {
  draft: ReceiptDraft
  categories: string[]
  currency: string
  onSaved: (done: ReceiptCommitted) => void
  /** The frontier model read it again: the form starts over from the new reading. */
  onReread: (draft: ReceiptDraft) => void
  onCancel: () => void
  /** Save it on this expense (which is not changed), not as a new one. `replace`: it has one. */
  attach?: { expense: Expense; replace: boolean }
}

const num = (text: string) => {
  const n = Number(text.replace(',', '.'))
  return Number.isFinite(n) ? n : NaN
}

/** What was read from the receipt, as a form to check. Nothing is saved before Save. */
export default function ReceiptReview({
  draft,
  categories,
  currency,
  onSaved,
  onReread,
  onCancel,
  attach,
}: Props) {
  const save = useSaveReceipt()
  const reread = useRereadReceipt()
  const canReread = useReceiptsStatus().data?.frontier_ready && draft.method !== 'frontier'
  const [store, setStore] = useState(draft.store)
  const [date, setDate] = useState(draft.date)
  const [total, setTotal] = useState(String(Number(draft.total)))
  const [rows, setRows] = useState<Row[]>(
    draft.items.map((i) => ({
      name: i.name,
      qty: String(Number(i.qty)),
      amount: String(Number(i.amount)),
      category: i.category,
    })),
  )
  const [split, setSplit] = useState(false)
  const [category, setCategory] = useState('')
  const [error, setError] = useState<string>()

  const spent = useMemo(
    () => rows.reduce((sum, r) => sum + (Number.isFinite(num(r.amount)) ? num(r.amount) : 0), 0),
    [rows],
  )
  // the one category when the receipt stays a single expense: where most of the money went
  const biggest = useMemo(() => {
    const by = new Map<string, number>()
    for (const r of rows) by.set(r.category, (by.get(r.category) ?? 0) + (num(r.amount) || 0))
    return [...by.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? categories[0] ?? ''
  }, [rows, categories])
  const chosen = category || biggest
  const totalNumber = num(total)
  const off =
    rows.length > 0 && Number.isFinite(totalNumber) && Math.abs(spent - totalNumber) > 0.05
  const patch = (i: number, p: Partial<Row>) =>
    setRows((old) => old.map((r, n) => (n === i ? { ...r, ...p } : r)))

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    setError(undefined)
    if (!date) return setError('Choose the date.')
    if (!(totalNumber > 0)) return setError('The total must be above 0.')
    for (const r of rows) {
      if (!r.name.trim()) return setError('Every item needs a name.')
      if (!Number.isFinite(num(r.amount))) return setError(`“${r.name}” needs an amount.`)
      if (!categories.includes(r.category)) return setError(`Choose a category for “${r.name}”.`)
    }
    if (!attach && !split && !categories.includes(chosen)) return setError('Choose a category.')
    try {
      const done = await save.mutateAsync({
        draft_id: draft.draft_id,
        date,
        store: store.trim(),
        total: totalNumber,
        split: attach ? false : split,
        category: attach ? '' : chosen,
        expense_id: attach?.expense.id,
        replace: attach?.replace ?? false,
        items: rows.map((r) => ({
          name: r.name.trim(),
          qty: num(r.qty) > 0 ? num(r.qty) : 1,
          amount: num(r.amount),
          category: r.category,
        })),
      })
      onSaved(done)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4" aria-label="Check the receipt">
      <p className="text-sm text-slate-600">
        {draft.method === 'frontier'
          ? 'Read by your frontier model.'
          : draft.method === 'pdf-text'
            ? 'Read from the PDF’s text.'
            : 'Read on the Pi.'}{' '}
        Check every line: nothing is saved until you press Save.
      </p>
      {draft.warnings.length > 0 && (
        <ul className="list-inside list-disc rounded-2xl bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {draft.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
      {canReread && (
        <div className="text-sm">
          <button
            type="button"
            disabled={reread.isPending}
            onClick={() =>
              confirm(
                'Read this receipt again with your frontier model? Its picture is sent to the provider, once.',
              ) && reread.mutate(draft.draft_id, { onSuccess: onReread })
            }
            className="rounded-full border border-slate-900/10 px-4 py-1.5 hover:bg-slate-900/5 disabled:opacity-50"
          >
            {reread.isPending ? 'Reading it again…' : 'Read again with the frontier model'}
          </button>
          {reread.isError && (
            <p role="alert" className="mt-2 text-rose-800">
              {reread.error.message}
            </p>
          )}
        </div>
      )}
      <details className="text-sm">
        <summary className="cursor-pointer text-sky-800">Show the receipt</summary>
        {draft.file_kind === 'image' ? (
          <img
            src={`/api/receipts/pending/${draft.draft_id}/file`}
            alt="The receipt you sent"
            className="mt-2 max-h-96 rounded-2xl border border-slate-900/10"
          />
        ) : (
          <a
            href={`/api/receipts/pending/${draft.draft_id}/file`}
            target="_blank"
            rel="noreferrer"
            className="mt-2 inline-block text-sky-800 underline"
          >
            Open the PDF
          </a>
        )}
        {draft.text && (
          <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap rounded-2xl bg-slate-900/5 p-3 text-xs">
            {draft.text}
          </pre>
        )}
      </details>

      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Store">
          <input value={store} onChange={(e) => setStore(e.target.value)} className={inputClass} />
        </Field>
        <Field label="Date">
          <input
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            className={inputClass}
          />
        </Field>
        <Field label={`Total (${currency})`}>
          <input
            inputMode="decimal"
            value={total}
            onChange={(e) => setTotal(e.target.value)}
            className={inputClass}
          />
        </Field>
      </div>

      <ul className="space-y-2" aria-label="Items">
        {rows.map((r, i) => (
          <li
            key={i}
            className="flex flex-wrap items-center gap-2 rounded-2xl bg-slate-900/[0.03] p-2"
          >
            <input
              aria-label={`Item ${i + 1} name`}
              value={r.name}
              onChange={(e) => patch(i, { name: e.target.value })}
              className={`${inputClass} min-w-40 flex-1`}
            />
            <input
              aria-label={`Item ${i + 1} amount`}
              inputMode="decimal"
              value={r.amount}
              onChange={(e) => patch(i, { amount: e.target.value })}
              className={`${inputClass} w-28`}
            />
            <select
              aria-label={`Item ${i + 1} category`}
              value={r.category}
              onChange={(e) => patch(i, { category: e.target.value })}
              className={`${inputClass} field-select w-36 capitalize`}
            >
              {!categories.includes(r.category) && <option value={r.category}>{r.category}</option>}
              {categories.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
            <button
              type="button"
              aria-label={`Remove item ${i + 1}`}
              onClick={() => setRows((old) => old.filter((_, n) => n !== i))}
              className="grid size-9 place-items-center rounded-full text-slate-500 hover:bg-rose-50 hover:text-rose-700"
            >
              <X className="size-4" aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
      <button
        type="button"
        onClick={() =>
          setRows((old) => [
            ...old,
            { name: '', qty: '1', amount: '', category: categories[0] ?? '' },
          ])
        }
        className="inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-sm text-sky-800 hover:bg-sky-50"
      >
        <Plus className="size-4" aria-hidden="true" /> Add an item
      </button>

      <p className={`text-sm ${off ? 'text-amber-800' : 'text-slate-600'}`} role="status">
        Items add up to{' '}
        <span className="figure font-semibold">{money(String(spent), currency)}</span>
        {off && `, but the total says ${money(String(totalNumber), currency)}`}.
      </p>

      {attach && (
        <p className="rounded-2xl bg-sky-50 px-4 py-3 text-sm text-sky-900">
          This receipt is saved on the {money(attach.expense.amount, attach.expense.currency)}{' '}
          <span className="capitalize">{attach.expense.category}</span> expense from{' '}
          {attach.expense.date}
          {attach.replace && ', in place of its current receipt'}. The expense itself is not
          changed.
          {Number.isFinite(totalNumber) &&
            Math.abs(totalNumber - Number(attach.expense.amount)) > 1 && (
              <span className="mt-1 block text-amber-800">
                The receipt total ({money(String(totalNumber), currency)}) is not the same as the
                expense. Check that this is the right one.
              </span>
            )}
        </p>
      )}
      {!attach && (
        <Switch
          label="Split into one expense per category"
          hint="Groceries and household things become two expenses, each with its own total. Off: one expense for the whole receipt."
          checked={split}
          onChange={setSplit}
        />
      )}
      {!attach && !split && (
        <Field label="Category of the expense">
          <select
            value={chosen}
            onChange={(e) => setCategory(e.target.value)}
            className={`${inputClass} field-select capitalize`}
          >
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </Field>
      )}

      <FormActions saving={save.isPending} error={error} onCancel={onCancel} label="Save receipt" />
    </form>
  )
}
