import { AlertCircle, Check, Pencil, Trash2 } from 'lucide-react'
import { cloneElement, isValidElement, useId, useState, type ReactNode } from 'react'

/** Every text box, date, time and select in the app: soft fill, clear focus ring.
 *  Selects also take `field-select` (chevron, in index.css). */
export const inputClass =
  'field w-full min-h-12 rounded-2xl border border-slate-900/10 bg-white/70 px-4 py-3 text-[15px] text-slate-900 shadow-[inset_0_1px_2px_rgb(15_23_42/0.04)] transition placeholder:text-slate-400 hover:border-slate-900/20 focus:border-sky-500 focus:bg-white focus:outline-none focus:ring-4 focus:ring-sky-500/15 disabled:cursor-not-allowed disabled:opacity-45 aria-[invalid=true]:border-rose-500 aria-[invalid=true]:focus:ring-rose-500/15'

export const primaryButton =
  'inline-flex h-11 items-center justify-center gap-1.5 rounded-full bg-sky-700 px-6 text-sm font-semibold text-white shadow-[0_6px_16px_-6px] shadow-sky-700/50 transition hover:bg-sky-800 active:scale-[0.98] disabled:opacity-50 disabled:shadow-none'
export const quietButton =
  'inline-flex h-11 items-center justify-center rounded-full px-5 text-sm font-medium text-slate-600 transition hover:bg-slate-900/5 hover:text-slate-900'
const rowButton =
  'inline-flex h-8 items-center gap-1 rounded-full px-2.5 text-xs font-medium transition'

type FieldProps = { label: string; error?: string; children: ReactNode; className?: string }

/**
 * Label + control + error. The control is the label's child (so they are linked); the
 * error sits outside the label so it is not read as part of the field's name.
 */
export function Field({ label, error, children, className = '' }: FieldProps) {
  const errorId = useId()
  return (
    <div className={`text-sm ${className}`}>
      <label className="block">
        <span className="mb-1.5 block px-1 text-[13px] font-medium text-slate-700">{label}</span>
        {error && isValidElement<{ 'aria-describedby'?: string }>(children)
          ? cloneElement(children, { 'aria-describedby': errorId })
          : children}
      </label>
      {error && (
        <span id={errorId} className="mt-1.5 flex items-center gap-1 px-1 text-xs text-rose-700">
          <AlertCircle className="size-3.5 shrink-0" aria-hidden="true" />
          {error}
        </span>
      )}
    </div>
  )
}

type ActionsProps = { saving: boolean; error?: string; onCancel?: () => void; label?: string }

export function FormActions({ saving, error, onCancel, label = 'Save' }: ActionsProps) {
  return (
    <div className="col-span-full pt-1">
      {error && (
        <p
          role="alert"
          className="mb-3 flex items-start gap-2 rounded-2xl bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={saving} className={primaryButton}>
          <Check className="size-4" aria-hidden="true" />
          {saving ? 'Saving…' : label}
        </button>
        {onCancel && (
          <button type="button" onClick={onCancel} className={quietButton}>
            Cancel
          </button>
        )}
      </div>
    </div>
  )
}

/** Delete needs a second click: "Delete" -> "Delete? Yes / No". */
export function ConfirmDelete({ onConfirm, what }: { onConfirm: () => void; what: string }) {
  const [asking, setAsking] = useState(false)
  if (!asking) {
    return (
      <button
        type="button"
        onClick={() => setAsking(true)}
        aria-label={`Delete ${what}`}
        className={`${rowButton} text-slate-500 hover:bg-rose-50 hover:text-rose-700`}
      >
        <Trash2 className="size-3.5" aria-hidden="true" />
        <span className="hidden sm:inline">Delete</span>
      </button>
    )
  }
  return (
    <span className="flex items-center gap-1 text-xs">
      <span className="text-slate-600">Delete?</span>
      <button
        type="button"
        onClick={() => {
          setAsking(false)
          onConfirm()
        }}
        className={`${rowButton} bg-rose-700 text-white hover:bg-rose-800`}
      >
        Yes, delete
      </button>
      <button
        type="button"
        onClick={() => setAsking(false)}
        className={`${rowButton} text-slate-600 hover:bg-slate-900/5`}
      >
        No
      </button>
    </span>
  )
}

export function EditButton({ onClick, what }: { onClick: () => void; what: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={`Edit ${what}`}
      className={`${rowButton} text-slate-500 hover:bg-sky-500/10 hover:text-sky-700`}
    >
      <Pencil className="size-3.5" aria-hidden="true" />
      <span className="hidden sm:inline">Edit</span>
    </button>
  )
}

/** A checkbox shown as a pill that fills when on (e.g. "All day"). */
export function ToggleChip({
  label,
  checked,
  onChange,
}: {
  label: string
  checked: boolean
  onChange: (on: boolean) => void
}) {
  return (
    <label className="inline-flex min-h-12 cursor-pointer select-none items-center gap-2 rounded-2xl border border-slate-900/10 bg-white/70 px-4 text-[15px] font-medium text-slate-700 transition hover:border-slate-900/20 has-[:checked]:border-sky-500 has-[:checked]:bg-sky-500/10 has-[:checked]:text-sky-800 has-[:focus-visible]:ring-4 has-[:focus-visible]:ring-sky-500/20">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="size-4 accent-sky-600"
      />
      {label}
    </label>
  )
}
