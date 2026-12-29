import { Camera, Loader2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { Expense, ReceiptCommitted, ReceiptDraft } from '../api/client'
import { primaryButton, quietButton } from '../forms/FormParts'
import { money } from '../format'
import { useCancelDraft, useReceiptsStatus, useScanReceipt } from '../hooks/useReceipts'
import ReceiptReview from './ReceiptReview'

type Props = {
  categories: string[]
  currency: string
  /** Put the receipt on this expense (left as it is) instead of making a new expense. */
  attach?: { expense: Expense; replace: boolean }
  /** After it is saved or given up, when attaching. */
  onClose?: () => void
  /** A file already chosen (in the Log expense form): it is read as soon as this shows. */
  file?: File
}

/** Expenses → Add a receipt: a photo or PDF in, a form to check, then saved. */
export default function ReceiptUpload({ categories, currency, attach, onClose, file }: Props) {
  const status = useReceiptsStatus()
  const scan = useScanReceipt()
  const cancel = useCancelDraft()
  const input = useRef<HTMLInputElement>(null)
  const [draft, setDraft] = useState<ReceiptDraft>()
  const [done, setDone] = useState<ReceiptCommitted>()
  const s = status.data

  function pick(file: File | undefined) {
    if (!file) return
    setDone(undefined)
    scan.mutate(file, { onSuccess: setDraft })
    if (input.current) input.current.value = ''
  }

  const started = useRef(false)
  useEffect(() => {
    if (file && !started.current) {
      started.current = true
      scan.mutate(file, { onSuccess: setDraft })
    }
  }, [file, scan])

  function drop() {
    if (draft) cancel.mutate(draft.draft_id)
    setDraft(undefined)
    onClose?.()
  }

  if (draft) {
    return (
      <ReceiptReview
        key={`${draft.draft_id}-${draft.method}`}
        draft={draft}
        categories={categories}
        currency={currency}
        onCancel={drop}
        onReread={setDraft}
        attach={attach}
        onSaved={(d) => {
          setDraft(undefined)
          setDone(d)
          onClose?.()
        }}
      />
    )
  }

  const cannotReadPhotos = s && !s.photos && !s.frontier
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">
        {attach
          ? 'Take a photo of the receipt or choose a PDF. You check what Elsa read before it is saved on this expense.'
          : 'Take a photo of a receipt or choose a PDF. Elsa reads the items and prices, you check them, and only then are they saved (with the photo, so you can look at it later).'}{' '}
        {s?.frontier
          ? 'Your frontier model reads it: the picture is sent to that provider.'
          : 'It is read on the Pi; nothing leaves your home.'}
      </p>
      {cannotReadPhotos && (
        <p role="alert" className="rounded-2xl bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Photos can’t be read on this Pi yet (Tesseract is not installed), so only PDFs with text
          work. See the Pi setup notes, or turn on “Read my receipts” under the frontier model in
          Settings.
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <input
          ref={input}
          type="file"
          accept="image/*,application/pdf"
          aria-label="Receipt photo or PDF"
          className="sr-only"
          onChange={(e) => pick(e.target.files?.[0])}
        />
        <button
          type="button"
          className={primaryButton}
          disabled={scan.isPending}
          onClick={() => input.current?.click()}
        >
          {scan.isPending ? (
            <Loader2 className="size-4 animate-spin" aria-hidden="true" />
          ) : (
            <Camera className="size-4" aria-hidden="true" />
          )}
          {scan.isPending
            ? 'Reading the receipt…'
            : attach
              ? 'Choose the receipt'
              : 'Add a receipt'}
        </button>
        {attach && !scan.isPending && (
          <button type="button" className={quietButton} onClick={onClose}>
            Cancel
          </button>
        )}
        {scan.isPending && (
          <span className="text-sm text-slate-600" role="status">
            This takes about 10 seconds on the Pi.
          </span>
        )}
      </div>
      {scan.isError && (
        <p role="alert" className="rounded-2xl bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {scan.error.message}
        </p>
      )}
      {done && (
        <p role="status" className="rounded-2xl bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          Saved{done.receipt.store ? ` ${done.receipt.store}` : ''}: {done.receipt.items.length}{' '}
          items, {done.expenses.length === 1 ? 'one expense' : `${done.expenses.length} expenses`} (
          {money(String(done.expenses.reduce((a, e) => a + Number(e.amount), 0)), currency)}
          ).
        </p>
      )}
    </div>
  )
}
