import type { BudgetStatus } from '../api/client'
import { money } from '../format'

/** Spent this month against the monthly budget. Over budget is said in words, not only
 * in colour. */
export default function BudgetBar({
  budget,
  currency,
}: {
  budget: BudgetStatus
  currency: string
}) {
  const over = Number(budget.left) < 0
  const width = Math.min(budget.percent, 100)
  return (
    <div className="mb-3">
      <div className="mb-1 flex flex-wrap justify-between gap-x-3 text-sm">
        <span className="text-slate-600">Budget {money(budget.monthly, currency)} / month</span>
        <span className={over ? 'font-medium text-rose-700' : 'text-slate-600'}>
          {over
            ? `⚠ Over by ${money(String(-Number(budget.left)), currency)}`
            : `${money(budget.left, currency)} left`}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label="Budget used this month"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={budget.percent}
        aria-valuetext={`${budget.percent}% of the monthly budget used`}
        className="h-2.5 overflow-hidden rounded-full bg-slate-900/[0.07]"
      >
        <div
          className={`h-full rounded-full ${over ? 'bg-rose-600' : 'bg-gradient-to-r from-sky-400 to-sky-600'}`}
          style={{ width: `${width}%` }}
        />
      </div>
    </div>
  )
}
