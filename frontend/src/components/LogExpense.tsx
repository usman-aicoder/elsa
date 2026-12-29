import { Paperclip, X } from 'lucide-react'
import { useRef, useState } from 'react'
import type { Expense, ExpenseIn } from '../api/client'
import ExpenseForm from '../forms/ExpenseForm'
import ReceiptUpload from './ReceiptUpload'

type Props = {
  defaultDate: string
  categories: string[]
  currency: string
  onSave: (body: ExpenseIn) => Promise<Expense>
}

/**
 * Log an expense, with a receipt if there is one. The receipt is optional: Save with the
 * amount and category typed puts the receipt on that expense; with the fields empty the receipt
 * itself makes the expense (its total, date and categories are read from it).
 */
export default function LogExpense({ defaultDate, categories, currency, onSave }: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File>()
  // what is being read now: on the expense just saved, or on its own (the receipt makes one)
  const [reading, setReading] = useState<{ file: File; expense?: Expense }>()

  function finish() {
    setReading(undefined)
    setFile(undefined)
  }

  if (reading) {
    return (
      <ReceiptUpload
        key={reading.file.name + (reading.expense?.id ?? 'new')}
        file={reading.file}
        categories={categories}
        currency={currency}
        attach={reading.expense ? { expense: reading.expense, replace: false } : undefined}
        onClose={finish}
      />
    )
  }

  return (
    <ExpenseForm
      defaultDate={defaultDate}
      categories={categories}
      currency={currency}
      onSave={async (body) => {
        const expense = await onSave(body)
        if (file) setReading({ file, expense })
      }}
      onEmpty={file ? () => setReading({ file }) : undefined}
      extra={
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={input}
            type="file"
            accept="image/*,application/pdf"
            aria-label="Receipt photo or PDF"
            className="sr-only"
            onChange={(e) => {
              setFile(e.target.files?.[0])
              if (input.current) input.current.value = ''
            }}
          />
          <button
            type="button"
            onClick={() => input.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-full border border-slate-900/10 bg-white/60 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-white"
          >
            <Paperclip className="size-4" aria-hidden="true" />
            {file ? 'Change the receipt' : 'Add a receipt (optional)'}
          </button>
          {file && (
            <span className="inline-flex items-center gap-1 rounded-full bg-sky-500/10 px-3 py-1 text-xs font-medium text-sky-900">
              {file.name}
              <button
                type="button"
                aria-label="Remove the receipt"
                onClick={() => setFile(undefined)}
                className="rounded-full p-0.5 hover:bg-sky-500/20"
              >
                <X className="size-3" aria-hidden="true" />
              </button>
            </span>
          )}
          <span className="basis-full text-xs text-slate-500">
            {file
              ? 'Fill in the amount and category to put this receipt on that expense, or leave them empty and the receipt makes the expense.'
              : 'A photo or PDF. Elsa reads the items and you check them before anything is saved.'}
          </span>
        </div>
      }
    />
  )
}
