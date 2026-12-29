import { Wallet } from 'lucide-react'
import { Link } from 'react-router'
import type { BudgetStatus, Money } from '../api/client'
import { money as fmt } from '../format'
import BudgetBar from './BudgetBar'
import SpendChart from './SpendChart'
import Tile, { Empty } from './Tile'
import Trend from './ui/Trend'

type Props = { money: Money; budget?: BudgetStatus | null; className?: string }

export default function MoneyTile({ money, budget, className = '' }: Props) {
  const { week, month, currency } = money
  const biggest = Math.max(...week.by_category.map((c) => Number(c.total)), 1)
  return (
    <Tile
      title="Expenses"
      icon={Wallet}
      className={className}
      badge={
        <Link
          to="/expenses"
          className="rounded-full px-3 py-1 text-xs font-medium text-sky-700 hover:bg-sky-500/10"
        >
          All expenses
        </Link>
      }
    >
      <div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
        <div className="min-w-0">
          <dl className="space-y-4">
            <div>
              <dt className="text-sm text-slate-600">Spent this month</dt>
              <dd>
                <p className="figure text-4xl font-semibold text-slate-900 sm:text-[2.75rem]">
                  {fmt(month.total, currency)}
                </p>
                <Trend
                  current={Number(month.total)}
                  previous={Number(money.prev_month_to_date)}
                  than="last month"
                />
              </dd>
            </div>
            <div>
              <dt className="text-sm text-slate-600">This week</dt>
              <dd>
                <p className="figure text-2xl font-semibold text-slate-900">
                  {fmt(week.total, currency)}
                </p>
                <Trend
                  current={Number(week.total)}
                  previous={Number(money.prev_week_to_date)}
                  than="last week"
                />
              </dd>
            </div>
          </dl>
          {budget && (
            <div className="mt-5">
              <BudgetBar budget={budget} currency={currency} />
            </div>
          )}
        </div>
        {/* `?? []`: a Pi not yet updated sends no daily totals */}
        <SpendChart daily={money.daily ?? []} currency={currency} />
      </div>

      <div className="mt-5 border-t border-slate-900/5 pt-4">
        {week.by_category.length === 0 ? (
          <Empty>Nothing spent this week</Empty>
        ) : (
          <ul aria-label="This week by category" className="grid gap-x-8 gap-y-2.5 sm:grid-cols-2">
            {week.by_category.map((c) => (
              <li key={c.category} className="text-sm">
                <div className="flex justify-between gap-3">
                  <span className="capitalize text-slate-700">{c.category}</span>
                  <span className="tabular-nums font-medium">{fmt(c.total, currency)}</span>
                </div>
                <div className="mt-1 h-1 rounded-full bg-slate-900/5" aria-hidden="true">
                  <div
                    className="h-full rounded-full bg-sky-500"
                    style={{ width: `${(Number(c.total) / biggest) * 100}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
      {money.other_currency_count > 0 && (
        <p className="mt-3 text-xs text-amber-700">
          {money.other_currency_count} expense(s) in other currencies are not included
        </p>
      )}
    </Tile>
  )
}
