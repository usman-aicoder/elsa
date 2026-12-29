import { ChartColumnBig, Coins, PiggyBank, Receipt, ReceiptText, Tags, Wallet } from 'lucide-react'
import { Fragment, useState } from 'react'
import type { Expense, ExpenseIn } from '../api/client'
import CategoryChart from '../components/CategoryChart'
import ListRow from '../components/ListRow'
import LogExpense from '../components/LogExpense'
import ReceiptItems from '../components/ReceiptItems'
import ReceiptUpload from '../components/ReceiptUpload'
import MonthPicker from '../components/MonthPicker'
import PageHeader from '../components/PageHeader'
import Tile, { Empty } from '../components/Tile'
import { Motto, StatRow } from '../components/ui/StatTile'
import ExpenseForm from '../forms/ExpenseForm'
import { ConfirmDelete, EditButton } from '../forms/FormParts'
import { money, shortDate } from '../format'
import { useCrud, useExpenses, useExpenseSummary, usePreferences } from '../hooks/useData'
import { useDeleteReceipt, useRecentReceipts } from '../hooks/useReceipts'
import { useToday } from '../hooks/useToday'
import { monthRange } from '../months'

/** First letter of the category in a soft circle: a quick visual anchor per row. */
function Initial({ category }: { category: string }) {
  return (
    <span
      aria-hidden="true"
      className="grid size-10 place-items-center rounded-full bg-sky-500/10 text-sm font-semibold uppercase text-sky-800"
    >
      {category.slice(0, 1)}
    </span>
  )
}

export default function ExpensesPage() {
  const { today, currency } = useToday()
  const [month, setMonth] = useState(today.slice(0, 7))
  const { from, to } = monthRange(month)
  const expenses = useExpenses(from, to)
  const summary = useExpenseSummary(from)
  const categories = usePreferences().data?.expense_categories ?? []
  const crud = useCrud<ExpenseIn, Expense>('expenses', '/api/expenses')
  const [editing, setEditing] = useState<string>()
  const [showing, setShowing] = useState<string>() // the expense whose receipt is open
  // the expense that is getting a receipt now (replace: it already has one)
  const [attaching, setAttaching] = useState<{ id: string; replace: boolean }>()
  const removeReceipt = useDeleteReceipt()
  const receipts = new Map((useRecentReceipts().data ?? []).map((r) => [r.id, r]))
  const list = expenses.data ?? []
  const total = Number(summary.data?.total ?? 0)
  const top = [...(summary.data?.by_category ?? [])].sort(
    (a, b) => Number(b.total) - Number(a.total),
  )[0]
  const withReceipt = list.filter((x) => x.receipt_id).length
  const stats = [
    {
      label: 'Spent',
      value: money(summary.data?.total ?? '0', currency),
      icon: Wallet,
      foot: `in ${new Date(`${month}-15`).toLocaleString('en-GB', { month: 'long' })}`,
    },
    {
      label: 'Expenses',
      value: list.length,
      icon: Coins,
      foot: list.length
        ? `about ${money(String(Math.round(total / list.length)), currency)} each`
        : 'none yet',
    },
    {
      label: 'Biggest category',
      value: top ? top.category[0].toUpperCase() + top.category.slice(1) : '—',
      icon: Tags,
      foot: top
        ? `${money(top.total, currency)} · ${total ? Math.round((Number(top.total) / total) * 100) : 0}%`
        : 'nothing spent yet',
    },
    {
      label: 'With a receipt',
      value: withReceipt,
      icon: ReceiptText,
      foot: list.length ? `of ${list.length} expenses` : 'add one with a photo',
    },
  ]

  return (
    <main>
      <PageHeader
        title="Expenses"
        subtitle={
          summary.data ? (
            <>
              <span className="figure font-semibold">{money(summary.data.total, currency)}</span>{' '}
              spent this month
            </>
          ) : undefined
        }
        tagline={['Track', 'Save', 'Grow']}
        actions={<MonthPicker month={month} onChange={setMonth} />}
      />
      {summary.data && expenses.data && <StatRow stats={stats} />}
      <div className="grid items-start gap-5 sm:gap-6 lg:grid-cols-2">
        <Tile title="Log expense" icon={Receipt} className="lg:col-span-2">
          <LogExpense
            defaultDate={today}
            categories={categories}
            currency={currency}
            onSave={(body) => crud.create.mutateAsync(body)}
          />
        </Tile>
        <Tile title="By category" icon={ChartColumnBig}>
          {summary.data && summary.data.by_category.length === 0 && (
            <Empty>Nothing spent this month</Empty>
          )}
          {summary.data && <CategoryChart period={summary.data} currency={currency} />}
        </Tile>
        <Tile title="Spending" icon={ReceiptText}>
          {expenses.isPending && <Empty>Loading…</Empty>}
          {expenses.data?.length === 0 && <Empty>No expenses this month</Empty>}
          <ul className="space-y-0.5">
            {expenses.data?.map((x) =>
              editing === x.id ? (
                <li key={x.id} className="rounded-2xl bg-slate-900/[0.03] p-3">
                  <ExpenseForm
                    initial={x}
                    defaultDate={x.date}
                    categories={categories}
                    currency={x.currency}
                    onSave={async (body) => {
                      await crud.update.mutateAsync({ id: x.id, body })
                      setEditing(undefined)
                    }}
                    onCancel={() => setEditing(undefined)}
                  />
                </li>
              ) : (
                <Fragment key={x.id}>
                  <ListRow
                    lead={<Initial category={x.category} />}
                    main={
                      <>
                        <span className="capitalize">{x.category}</span>
                        {x.note && <span className="font-normal text-slate-500"> · {x.note}</span>}
                      </>
                    }
                    aside={money(x.amount, x.currency)}
                    sub={
                      <>
                        {shortDate(x.date)}
                        {x.receipt_id && receipts.has(x.receipt_id) ? (
                          <button
                            type="button"
                            aria-expanded={showing === x.id}
                            onClick={() => setShowing(showing === x.id ? undefined : x.id)}
                            className="ml-2 rounded-full bg-sky-500/10 px-2 py-0.5 text-xs font-medium text-sky-800 hover:bg-sky-500/20"
                          >
                            Receipt · {receipts.get(x.receipt_id)!.items.length} items
                          </button>
                        ) : (
                          <button
                            type="button"
                            aria-label={`Add a receipt to ${x.category} ${x.amount}`}
                            onClick={() => setAttaching({ id: x.id, replace: false })}
                            className="ml-2 rounded-full px-2 py-0.5 text-xs font-medium text-slate-500 hover:bg-slate-900/5 hover:text-sky-800"
                          >
                            + Receipt
                          </button>
                        )}
                      </>
                    }
                    actions={
                      <>
                        <EditButton
                          what={`${x.category} ${x.amount}`}
                          onClick={() => setEditing(x.id)}
                        />
                        <ConfirmDelete
                          what={`${x.category} ${x.amount}`}
                          onConfirm={() => crud.remove.mutate(x.id)}
                        />
                      </>
                    }
                  />
                  {showing === x.id && x.receipt_id && receipts.has(x.receipt_id) && (
                    <li className="mb-2 space-y-2 rounded-2xl bg-slate-900/[0.03] p-3">
                      <p className="text-xs text-slate-500">
                        From the receipt
                        {receipts.get(x.receipt_id)!.store
                          ? ` at ${receipts.get(x.receipt_id)!.store}`
                          : ''}
                      </p>
                      <ReceiptItems r={receipts.get(x.receipt_id)!} />
                      <div className="flex flex-wrap gap-1">
                        <button
                          type="button"
                          onClick={() => setAttaching({ id: x.id, replace: true })}
                          className="rounded-full px-3 py-1 text-xs font-medium text-sky-800 hover:bg-slate-900/5"
                        >
                          Replace the receipt…
                        </button>
                        <button
                          type="button"
                          disabled={removeReceipt.isPending}
                          onClick={() =>
                            confirm(
                              'Remove this receipt and its photo? The expense stays, and you can add a receipt again later.',
                            ) &&
                            removeReceipt.mutate(
                              { id: x.receipt_id!, expenses: false },
                              { onSuccess: () => setShowing(undefined) },
                            )
                          }
                          className="rounded-full px-3 py-1 text-xs font-medium text-slate-600 hover:bg-rose-50 hover:text-rose-700"
                        >
                          Remove the receipt
                        </button>
                      </div>
                    </li>
                  )}
                  {attaching?.id === x.id && (
                    <li className="mb-2 rounded-2xl bg-slate-900/[0.03] p-3">
                      <ReceiptUpload
                        categories={categories}
                        currency={currency}
                        attach={{ expense: x, replace: attaching.replace }}
                        onClose={() => setAttaching(undefined)}
                      />
                    </li>
                  )}
                </Fragment>
              ),
            )}
          </ul>
        </Tile>
      </div>
      <Motto icon={PiggyBank}>Spend with intention.</Motto>
    </main>
  )
}
