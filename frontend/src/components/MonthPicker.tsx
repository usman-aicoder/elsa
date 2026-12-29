import { format, parseISO } from 'date-fns'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { shiftMonth } from '../months'

type Props = { month: string; onChange: (month: string) => void }

export default function MonthPicker({ month, onChange }: Props) {
  const button =
    'grid size-9 place-items-center rounded-full text-slate-600 transition hover:bg-slate-900/5 hover:text-slate-900'
  return (
    <div className="surface flex items-center gap-1 rounded-full p-1">
      <button
        type="button"
        aria-label="Previous month"
        className={button}
        onClick={() => onChange(shiftMonth(month, -1))}
      >
        <ChevronLeft className="size-4" aria-hidden="true" />
      </button>
      <span
        aria-live="polite"
        className="min-w-32 text-center text-sm font-semibold text-slate-900"
      >
        {format(parseISO(`${month}-01`), 'MMMM yyyy')}
      </span>
      <button
        type="button"
        aria-label="Next month"
        className={button}
        onClick={() => onChange(shiftMonth(month, 1))}
      >
        <ChevronRight className="size-4" aria-hidden="true" />
      </button>
    </div>
  )
}
