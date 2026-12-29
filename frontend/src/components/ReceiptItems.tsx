import type { Receipt } from '../api/client'
import { money } from '../format'

/** What was bought on one receipt, and a link to its photo or PDF. */
export default function ReceiptItems({ r }: { r: Receipt }) {
  const what = r.store || 'receipt'
  return (
    <div className="space-y-2 text-sm">
      <ul aria-label={`Items on ${what}`} className="divide-y divide-slate-900/5">
        {r.items.map((i, n) => (
          <li key={n} className="flex justify-between gap-3 py-1">
            <span>
              {i.name}
              {Number(i.qty) !== 1 && <span className="text-slate-500"> × {Number(i.qty)}</span>}
              <span className="ml-2 text-xs capitalize text-slate-500">{i.category}</span>
            </span>
            <span className="figure">{money(i.amount, r.currency)}</span>
          </li>
        ))}
        {r.items.length === 0 && <li className="py-1 text-slate-500">No items saved.</li>}
      </ul>
      {r.file && (
        <a
          href={`/api/receipts/${r.id}/file`}
          target="_blank"
          rel="noreferrer"
          className="inline-block rounded-full px-3 py-1 text-xs font-medium text-sky-800 hover:bg-slate-900/5"
        >
          Open the {r.file.endsWith('.pdf') ? 'PDF' : 'photo'}
        </a>
      )}
    </div>
  )
}
