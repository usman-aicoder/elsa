import {
  Calculator,
  Leaf,
  ListChecks,
  Receipt,
  ShoppingBasket,
  ShoppingCart,
  Sparkles,
  SlidersHorizontal,
} from 'lucide-react'
import { Fragment, useState, type FormEvent } from 'react'
import type { GroceryLine, GrocerySuggestion, GroceryState } from '../api/client'
import CheaperOffers from '../components/CheaperOffers'
import PageHeader from '../components/PageHeader'
import Tile, { Empty } from '../components/Tile'
import { Motto, StatRow } from '../components/ui/StatTile'
import { Field, inputClass, primaryButton } from '../forms/FormParts'
import { money } from '../format'
import { useFrontier } from '../hooks/useFrontier'
import { useGrocery, useGroceryActions, useTranslateNames } from '../hooks/useGrocery'
import { useToday } from '../hooks/useToday'

const small =
  'rounded-full px-3 py-1 text-xs font-medium text-slate-600 hover:bg-slate-900/5 disabled:opacity-50'

const qtyText = (q: string) => (Number(q) === 1 ? '' : ` × ${Number(q)}`)

const GROUP_ORDER = ['food', 'kitchen & home', 'bathroom', 'other']
const GROUP_TITLE: Record<string, string> = {
  food: 'Food',
  'kitchen & home': 'Kitchen & home',
  bathroom: 'Bathroom',
  other: 'Other',
}

/** Rows under their group and label, in a fixed order: food first, other last. */
function grouped<T extends { group: string; label: string }>(rows: T[]) {
  const out: { group: string; label: string; rows: T[] }[] = []
  const sorted = [...rows].sort(
    (a, b) =>
      GROUP_ORDER.indexOf(a.group) - GROUP_ORDER.indexOf(b.group) || a.label.localeCompare(b.label),
  )
  for (const r of sorted) {
    const last = out[out.length - 1]
    if (last && last.group === r.group && last.label === r.label) last.rows.push(r)
    else out.push({ group: r.group, label: r.label, rows: [r] })
  }
  return out
}

function Heading({ group, label, first }: { group: string; label: string; first: boolean }) {
  return (
    <li role="presentation" className={first ? 'pb-0.5' : 'pt-3 pb-0.5'}>
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
        {GROUP_TITLE[group] ?? group} · {label}
      </p>
    </li>
  )
}

function ListItem({ line, currency }: { line: GroceryLine; currency: string }) {
  const { change, remove } = useGroceryActions()
  const [asking, setAsking] = useState(false)
  const done = line.status === 'done'
  return (
    <li className="rounded-2xl border border-slate-900/[0.06] bg-white/50 p-3">
      <div className="flex items-start gap-3">
        <input
          type="checkbox"
          checked={done}
          aria-label={`${line.name} bought`}
          onChange={() => change.mutate({ id: line.id, status: done ? 'open' : 'done' })}
          className="mt-1 size-5 accent-sky-700"
        />
        <div className="min-w-0 flex-1">
          <p className={`text-[15px] font-medium ${done ? 'text-slate-400 line-through' : ''}`}>
            {line.name}
            <span className="font-normal text-slate-500">{qtyText(line.qty)}</span>
          </p>
          {(line.note || line.shop) && (
            <p className="text-xs text-slate-500">
              {[line.note, line.shop && `usually at ${line.shop}`].filter(Boolean).join(' · ')}
            </p>
          )}
        </div>
        {line.price && !done && (
          <span className="figure text-sm text-slate-600">≈ {money(line.price, currency)}</span>
        )}
      </div>
      {!done && (
        <div className="mt-1 flex flex-wrap items-center gap-1 pl-8">
          <label className="text-xs text-slate-500">
            How many{' '}
            <input
              type="number"
              min="0.5"
              step="0.5"
              aria-label={`${line.name} quantity`}
              defaultValue={Number(line.qty)}
              onBlur={(e) => {
                const q = Number(e.target.value)
                if (q > 0 && q !== Number(line.qty)) change.mutate({ id: line.id, qty: q })
              }}
              className="w-16 rounded-lg border border-slate-900/10 bg-white/70 px-2 py-0.5 text-sm"
            />
          </label>
          {!asking ? (
            <button type="button" className={small} onClick={() => setAsking(true)}>
              Remove…
            </button>
          ) : (
            <>
              <button
                type="button"
                className={small}
                onClick={() => remove.mutate({ id: line.id })}
              >
                Just remove
              </button>
              <button
                type="button"
                className={small}
                onClick={() => remove.mutate({ id: line.id, feedback: 'skip' })}
              >
                Remove, not for 2 weeks
              </button>
              <button
                type="button"
                className={`${small} text-rose-700`}
                onClick={() => remove.mutate({ id: line.id, feedback: 'never' })}
              >
                Remove, never suggest
              </button>
              <button type="button" className={small} onClick={() => setAsking(false)}>
                Keep
              </button>
            </>
          )}
        </div>
      )}
    </li>
  )
}

function Suggested({ s, currency }: { s: GrocerySuggestion; currency: string }) {
  const { accept, rule } = useGroceryActions()
  return (
    <li className="rounded-2xl border border-slate-900/[0.06] bg-white/50 p-3">
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-[15px] font-medium">
          {s.name}
          <span className="font-normal text-slate-500">{qtyText(s.qty)}</span>
          {s.source === 'meal' && (
            <span className="ml-2 rounded-full bg-emerald-500/10 px-2 py-0.5 text-xs font-medium text-emerald-800">
              food plan
            </span>
          )}
        </p>
        {s.price && (
          <span className="figure text-sm text-slate-600">≈ {money(s.price, currency)}</span>
        )}
      </div>
      <p className="text-xs text-slate-500">
        {[s.note, s.shop && `usually at ${s.shop}`, s.printed && `on receipts: ${s.printed}`]
          .filter(Boolean)
          .join(' · ')}
      </p>
      <div className="mt-1 flex flex-wrap gap-1">
        <button
          type="button"
          className={`${small} text-sky-800`}
          onClick={() => accept.mutate([s.name])}
        >
          Add to the list
        </button>
        <button
          type="button"
          className={small}
          onClick={() => rule.mutate({ kind: 'skip', name: s.name })}
        >
          Not now
        </button>
        <button
          type="button"
          className={`${small} hover:text-rose-700`}
          onClick={() => rule.mutate({ kind: 'never', name: s.name })}
        >
          Never suggest
        </button>
        <button
          type="button"
          className={small}
          onClick={() => rule.mutate({ kind: 'always', name: s.name, cadence: 'weekly' })}
        >
          Always weekly
        </button>
      </div>
    </li>
  )
}

/** What the receipts of the last 30 days add up to, by label and by shop. */
function Spending({ s, currency }: { s: GroceryState['spending'] & object; currency: string }) {
  const translate = useTranslateNames()
  const frontier = useFrontier().data
  const top = Math.max(1, ...s.labels.map((l) => Number(l.total)))
  return (
    <Tile title="What you bought · last 30 days" icon={Receipt}>
      {s.labels.length === 0 ? (
        <Empty>No receipts in the last 30 days.</Empty>
      ) : (
        <>
          <p className="mb-3 text-sm text-slate-600">
            <span className="figure font-semibold">{money(s.total, currency)}</span> on receipts
          </p>
          <ul className="space-y-2" aria-label="Spending by label">
            {s.labels.map((l) => (
              <li key={l.label} className="text-sm">
                <div className="flex justify-between gap-3">
                  <span className="capitalize">{l.label}</span>
                  <span className="figure text-slate-600">{money(l.total, currency)}</span>
                </div>
                <div className="mt-1 h-1.5 rounded-full bg-slate-900/5">
                  <div
                    className="h-1.5 rounded-full bg-sky-600/70"
                    style={{ width: `${Math.max(3, (Number(l.total) / top) * 100)}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
          <p className="mt-4 text-xs font-medium text-slate-500">Shops</p>
          <ul className="mt-1 divide-y divide-slate-900/5 text-sm" aria-label="Spending by shop">
            {s.shops.map((x) => (
              <li key={x.shop} className="flex justify-between gap-3 py-1.5">
                <span>
                  {x.shop}
                  <span className="text-slate-500">
                    {' '}
                    · {x.trips} receipt{x.trips === 1 ? '' : 's'}
                  </span>
                </span>
                <span className="figure text-slate-600">{money(x.total, currency)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {s.unknown > 0 && (
        <div className="mt-4 rounded-2xl bg-slate-900/[0.03] p-3 text-xs text-slate-600">
          {s.unknown} item{s.unknown === 1 ? ' is' : 's are'} still named as printed on the receipt
          (not translated to English).{' '}
          {frontier?.key_set ? (
            <>
              <button
                type="button"
                className={`${small} text-sky-800`}
                disabled={translate.isPending}
                onClick={() => translate.mutate()}
              >
                {translate.isPending ? 'Translating…' : 'Translate them with the frontier model'}
              </button>{' '}
              Only the printed names are sent, nothing else, and only when you press this.
            </>
          ) : (
            'Add a frontier model key in Settings to translate them.'
          )}
          {translate.isError && (
            <span role="alert" className="mt-1 block text-rose-700">
              {translate.error.message}
            </span>
          )}
          {translate.data && (
            <span role="status" className="mt-1 block text-emerald-800">
              Translated {translate.data.translated}
              {translate.data.unknown ? `, ${translate.data.unknown} still unknown` : ''}.
            </span>
          )}
        </div>
      )}
    </Tile>
  )
}

/** Groceries: the shopping list, and what Elsa suggests from what the receipts show. */
export default function GroceryPage() {
  const { currency } = useToday()
  const grocery = useGrocery()
  const { add, accept, clearDone, forget } = useGroceryActions()
  const [name, setName] = useState('')
  const [qty, setQty] = useState('1')
  const g = grocery.data

  function submit(ev: FormEvent) {
    ev.preventDefault()
    if (!name.trim()) return
    add.mutate(
      { name: name.trim(), qty: Number(qty) > 0 ? Number(qty) : 1 },
      {
        onSuccess: () => {
          setName('')
          setQty('1')
        },
      },
    )
  }

  const open = g?.items.filter((i) => i.status === 'open') ?? []
  const done = g?.items.filter((i) => i.status === 'done') ?? []
  const error = add.error ?? accept.error ?? grocery.error
  const cost = (v: string | null | undefined) => (v != null && v !== '' ? money(v, currency) : '—')
  const stats = [
    { label: 'To buy', value: open.length, icon: ShoppingCart, foot: 'on the list now' },
    { label: 'In the basket', value: done.length, icon: ListChecks, foot: 'ticked off' },
    {
      label: 'About',
      value: open.length ? cost(g?.estimate) : '—',
      icon: Calculator,
      foot: open.length ? 'for the list, from past receipts' : 'the list is empty',
    },
    {
      label: 'Last 30 days',
      value: cost(g?.spending?.total),
      icon: Receipt,
      foot: g ? `from ${g.info.receipts} ${g.info.receipts === 1 ? 'receipt' : 'receipts'}` : '',
    },
  ]

  return (
    <main>
      <PageHeader title="Groceries" subtitle={g?.info.message} tagline={['List', 'Shop', 'Save']} />
      {g && <StatRow stats={stats} />}
      <div className="grid items-start gap-5 sm:gap-6 lg:grid-cols-2">
        <Tile title="Shopping list" icon={ShoppingBasket}>
          <form onSubmit={submit} className="mb-4 flex flex-wrap items-end gap-2">
            <Field label="Add to the list" className="min-w-40 flex-1">
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Milk"
                className={inputClass}
              />
            </Field>
            <Field label="How many" className="w-24">
              <input
                inputMode="decimal"
                value={qty}
                onChange={(e) => setQty(e.target.value)}
                className={inputClass}
              />
            </Field>
            <button
              type="submit"
              disabled={!name.trim() || add.isPending}
              className={primaryButton}
            >
              Add
            </button>
          </form>
          {error && (
            <p role="alert" className="mb-3 text-sm text-rose-700">
              {error.message}
            </p>
          )}
          {grocery.isPending && <Empty>Loading…</Empty>}
          {g && open.length === 0 && done.length === 0 && (
            <Empty>Nothing on the list. Add something, or take from the suggestions.</Empty>
          )}
          {open.length > 0 && (
            <ul className="space-y-2" aria-label="Shopping list items">
              {grouped(open).map((grp, n) => (
                <Fragment key={`${grp.group}/${grp.label}`}>
                  <Heading group={grp.group} label={grp.label} first={n === 0} />
                  {grp.rows.map((i) => (
                    <ListItem key={i.id} line={i} currency={currency} />
                  ))}
                </Fragment>
              ))}
            </ul>
          )}
          {g && open.length > 0 && Number(g.estimate) > 0 && (
            <p className="mt-3 text-sm text-slate-600">
              About <span className="figure font-semibold">{money(g.estimate, currency)}</span> for
              the list, going by what you paid before.
            </p>
          )}
          {done.length > 0 && (
            <div className="mt-4 space-y-2">
              <p className="text-xs font-medium text-slate-500">Bought</p>
              <ul className="space-y-2" aria-label="Bought items">
                {done.map((i) => (
                  <ListItem key={i.id} line={i} currency={currency} />
                ))}
              </ul>
              <button type="button" className={small} onClick={() => clearDone.mutate()}>
                Clear bought
              </button>
            </div>
          )}
        </Tile>

        <div className="space-y-5 sm:space-y-6">
          <Tile
            title="Suggested for the coming week"
            icon={Sparkles}
            badge={
              g && g.suggestions.length > 1 ? (
                <button
                  type="button"
                  className={`${small} text-sky-800`}
                  disabled={accept.isPending}
                  onClick={() => accept.mutate(g.suggestions.map((s) => s.name))}
                >
                  Add all
                </button>
              ) : undefined
            }
          >
            {g && g.suggestions.length === 0 && (
              <Empty>
                {g.info.learning
                  ? 'Nothing to suggest yet. Save a few receipts and I learn what you buy and how often.'
                  : 'Nothing is due: everything you usually buy is already on the list or was bought recently.'}
              </Empty>
            )}
            {g && g.suggestions.length > 0 && (
              <ul className="space-y-2" aria-label="Suggestions">
                {grouped(g.suggestions).map((grp, n) => (
                  <Fragment key={`${grp.group}/${grp.label}`}>
                    <Heading group={grp.group} label={grp.label} first={n === 0} />
                    {grp.rows.map((s) => (
                      <Suggested key={s.name} s={s} currency={currency} />
                    ))}
                  </Fragment>
                ))}
              </ul>
            )}
            <p className="mt-3 text-xs text-slate-500">
              Worked out from the items on your saved receipts (how often each product is bought and
              when it was last) and from what the food plan for the coming week needs
              {g && g.info.planned_meals > 0 ? ` (${g.info.planned_meals} planned meals)` : ''}.
              “Not now” hides it for two weeks; “Never suggest” for good. Ask in chat or Telegram
              too: “what should we buy?”, “how many milk did we buy this month?”, “what did we buy
              at ICA last week?”.
            </p>
          </Tile>

          <CheaperOffers currency={currency} />

          {g?.spending && <Spending s={g.spending} currency={currency} />}

          {g && g.rules.length > 0 && (
            <Tile title="What you told me" icon={SlidersHorizontal}>
              <ul className="divide-y divide-slate-900/5 text-sm" aria-label="Rules">
                {g.rules.map((r) => (
                  <li key={r.id} className="flex items-center justify-between gap-3 py-2">
                    <span>
                      {r.kind === 'never' && (
                        <>
                          Never suggest <strong>{r.name}</strong>
                        </>
                      )}
                      {r.kind === 'skip' && (
                        <>
                          Not suggesting <strong>{r.name}</strong> {r.detail}
                        </>
                      )}
                      {r.kind === 'always' && (
                        <>
                          Always <strong>{r.name}</strong>, {r.detail}
                        </>
                      )}
                    </span>
                    <button type="button" className={small} onClick={() => forget.mutate(r.id)}>
                      Forget
                    </button>
                  </li>
                ))}
              </ul>
            </Tile>
          )}
        </div>
      </div>
      <Motto icon={Leaf}>Buy what you need, waste less.</Motto>
    </main>
  )
}
