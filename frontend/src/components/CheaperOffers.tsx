import { Tag } from 'lucide-react'
import type { ItemOffers } from '../api/client'
import { money } from '../format'
import { useFindOffers, useOffers } from '../hooks/useGrocery'
import Tile, { Empty } from './Tile'

const small =
  'rounded-full px-3 py-1 text-xs font-medium text-sky-800 hover:bg-slate-900/5 disabled:opacity-50'

function Item({ it, currency }: { it: ItemOffers; currency: string }) {
  return (
    <li className="rounded-2xl border border-slate-900/[0.06] bg-white/50 p-3">
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-[15px] font-medium">{it.name}</p>
        {it.usual && (
          <span className="text-xs text-slate-500">
            usually ≈ {money(it.usual, currency)}
            {it.usual_shop ? ` at ${it.usual_shop}` : ''}
          </span>
        )}
      </div>
      {it.offers.length === 0 ? (
        <p className="text-xs text-slate-500">No price found.</p>
      ) : (
        <ul className="mt-1 space-y-1 text-sm">
          {it.offers.map((o, n) => (
            <li key={n} className="flex items-baseline justify-between gap-3">
              <span className="min-w-0">
                <span className={o.cheapest ? 'font-semibold' : ''}>{o.shop}</span>
                <span className="text-slate-500">
                  {' '}
                  · {o.product}
                  {o.unit ? `, ${o.unit}` : ''}
                </span>
                {o.offer && (
                  <span className="ml-2 rounded-full bg-amber-500/15 px-2 py-0.5 text-xs font-medium text-amber-900">
                    {o.offer_text || 'offer'}
                    {o.valid_until ? ` until ${o.valid_until.slice(5)}` : ''}
                  </span>
                )}
                {o.source && (
                  <a
                    href={o.source}
                    target="_blank"
                    rel="noreferrer"
                    className="ml-2 text-xs text-sky-800 underline"
                  >
                    source
                  </a>
                )}
              </span>
              <span
                className={`figure shrink-0 ${o.cheapest ? 'font-semibold' : 'text-slate-600'}`}
              >
                {money(o.price, currency)}
              </span>
            </li>
          ))}
        </ul>
      )}
      {it.below_usual && (
        <p className="mt-1 text-xs font-medium text-emerald-800">
          Cheaper than you usually pay (check that the size is the same).
        </p>
      )}
    </li>
  )
}

/** Groceries: this week's prices for the list, found on the web (Perplexity) on a button.
 *  Only the product names, the shops and the city are sent. */
export default function CheaperOffers({ currency }: { currency: string }) {
  const view = useOffers()
  const find = useFindOffers()
  const v = view.data
  if (!v?.send) return null
  const last = v.last
  return (
    <Tile
      title="Cheaper offers this week"
      icon={Tag}
      badge={
        v.send.length > 0 ? (
          <button
            type="button"
            className={small}
            disabled={find.isPending}
            onClick={() => find.mutate()}
          >
            {find.isPending ? 'Searching…' : last ? 'Search again' : 'Look for cheaper offers'}
          </button>
        ) : undefined
      }
    >
      {v.send.length === 0 ? (
        <Empty>Put things on the shopping list, then look for this week’s prices.</Empty>
      ) : (
        <p className="mb-3 text-xs text-slate-500">
          Sends only {v.send.join(', ')}
          {v.more ? ` (and not ${v.more} more)` : ''}, the shops ({v.shops.join(', ')}) and “
          {v.city}” to Perplexity, when you press the button. Web prices can be out of date: check
          the source before you go.
        </p>
      )}
      {find.isError && (
        <p role="alert" className="mb-3 text-sm text-rose-700">
          {find.error.message}
        </p>
      )}
      {last && (
        <div className="space-y-3">
          {last.best_shop && (
            <p className="text-sm">
              Cheapest for the most items: <strong>{last.best_shop}</strong>
            </p>
          )}
          {last.note && <p className="text-xs text-slate-500">{last.note}</p>}
          {last.items.length > 0 && (
            <ul className="space-y-2" aria-label="Offers">
              {last.items.map((it) => (
                <Item key={it.name} it={it} currency={currency} />
              ))}
            </ul>
          )}
          {last.answer && <p className="whitespace-pre-line text-sm">{last.answer}</p>}
          {last.dropped > 0 && (
            <p className="text-xs text-slate-500">
              Left out {last.dropped} answer{last.dropped === 1 ? '' : 's'} that did not check out
              (another shop, no price, or not on the list).
            </p>
          )}
          {last.sources.length > 0 && (
            <p className="text-xs text-slate-500">
              Sources:{' '}
              {last.sources.map((s, n) => (
                <span key={s.url}>
                  {n > 0 && ', '}
                  <a href={s.url} target="_blank" rel="noreferrer" className="underline">
                    {s.title}
                  </a>
                </span>
              ))}
            </p>
          )}
        </div>
      )}
    </Tile>
  )
}
