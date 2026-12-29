import { format, parseISO } from 'date-fns'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis } from 'recharts'
import type { DayTotal } from '../api/client'
import { money } from '../format'

type Row = { date: string; total: number; today: boolean }

/** Rounded top, square foot on the baseline. Colour comes from a class, so it follows the
 *  accent and dark mode (SVG attributes cannot read the theme's CSS variables). */
function DayBar(props: unknown) {
  const { x, y, width, height, payload } = props as {
    x: number
    y: number
    width: number
    height: number
    payload: Row
  }
  if (!height || height <= 0) {
    return <rect x={x} y={y - 2} width={width} height={2} rx={1} className="fill-slate-300" />
  }
  const r = Math.min(4, width / 2, height)
  const d = `M${x},${y + height}V${y + r}Q${x},${y} ${x + r},${y}H${x + width - r}Q${x + width},${y} ${x + width},${y + r}V${y + height}Z`
  return (
    <g>
      <path d={d} className={payload.today ? 'fill-sky-600' : 'fill-slate-400/70'} />
      {payload.today && <path d={d} fill="url(#spend-hatch)" />}
    </g>
  )
}

type TipProps = { active?: boolean; payload?: { payload: Row }[]; currency: string }

function Tip({ active, payload, currency }: TipProps) {
  const row = active ? payload?.[0]?.payload : undefined
  if (!row) return null
  return (
    <div className="surface-strong rounded-xl px-3 py-2 text-xs">
      <p className="text-slate-500">
        {row.today ? 'Today' : format(parseISO(row.date), 'EEE d MMM')}
      </p>
      <p className="text-sm font-semibold tabular-nums text-slate-900">
        {money(String(row.total), currency)}
      </p>
    </div>
  )
}

/** Spending per day for the last 14 days; today is the hatched bar. */
export default function SpendChart({ daily, currency }: { daily: DayTotal[]; currency: string }) {
  if (daily.length === 0) return null
  const rows: Row[] = daily.map((d, i) => ({
    date: d.date,
    total: Number(d.total),
    today: i === daily.length - 1,
  }))
  const top = rows.reduce((a, b) => (b.total > a.total ? b : a))
  const average = rows.reduce((s, r) => s + r.total, 0) / rows.length

  return (
    <figure className="min-w-0">
      <div className="h-40" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={rows}
            margin={{ top: 8, right: 0, bottom: 0, left: 0 }}
            barCategoryGap="22%"
          >
            <defs>
              <pattern
                id="spend-hatch"
                width="6"
                height="6"
                patternUnits="userSpaceOnUse"
                patternTransform="rotate(45)"
              >
                <line
                  x1="0"
                  y1="0"
                  x2="0"
                  y2="6"
                  stroke="white"
                  strokeOpacity="0.35"
                  strokeWidth="2"
                />
              </pattern>
            </defs>
            <XAxis
              dataKey="date"
              tickLine={false}
              axisLine={false}
              interval={0}
              tick={{ fontSize: 11, className: 'fill-slate-500' }}
              tickFormatter={(v: string) => format(parseISO(v), 'EEEEE')}
            />
            <Tooltip
              cursor={{ className: 'fill-slate-900/5' }}
              content={<Tip currency={currency} />}
              isAnimationActive={false}
            />
            <Bar dataKey="total" shape={DayBar} isAnimationActive={false} minPointSize={2} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="mt-2 flex flex-wrap justify-between gap-x-4 gap-y-1 text-xs text-slate-600">
        <span>Last 14 days · today is the striped bar</span>
        <span>
          Busiest {format(parseISO(top.date), 'EEE d MMM')} ·{' '}
          <span className="tabular-nums">{money(String(top.total), currency)}</span>
        </span>
        <span>
          Average <span className="tabular-nums">{money(average.toFixed(2), currency)}</span> a day
        </span>
      </figcaption>
    </figure>
  )
}
