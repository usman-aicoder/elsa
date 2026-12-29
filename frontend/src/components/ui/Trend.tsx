import { Minus, TrendingDown, TrendingUp } from 'lucide-react'

/** Percent change, or null when there is nothing to compare with. */
function change(current: number, previous: number): number | null {
  if (!(previous > 0)) return null
  return ((current - previous) / previous) * 100
}

type Props = {
  current: number
  previous: number
  /** "last month", "last week": the like-for-like stretch the backend compared with */
  than: string
}

/**
 * Spending trend in words and colour: less than before is good (green), more is a warning
 * (amber). The words carry the meaning; colour and arrow only repeat it.
 */
export default function Trend({ current, previous, than }: Props) {
  const pct = change(current, previous)
  if (pct === null) {
    return <p className="text-xs text-slate-500">Nothing to compare with {than}</p>
  }
  const n = Math.round(Math.abs(pct))
  if (n < 1) {
    return (
      <p className="flex items-center gap-1 text-xs font-medium text-slate-600">
        <Minus className="size-3.5" aria-hidden="true" />
        Same as {than}
      </p>
    )
  }
  const more = pct > 0
  const Icon = more ? TrendingUp : TrendingDown
  return (
    <p
      className={`flex items-center gap-1 text-xs font-medium ${
        more ? 'text-amber-700' : 'text-emerald-700'
      }`}
    >
      <Icon className="size-3.5" aria-hidden="true" />
      {n >= 100
        ? `${(current / previous).toFixed(1)}× ${than}`
        : `${n}% ${more ? 'more' : 'less'} than ${than}`}
    </p>
  )
}
