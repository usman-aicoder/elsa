import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { PeriodTotal } from '../api/client'
import { money } from '../format'
import { useTheme } from '../theme'

// One series (spending by category), so one hue: the accent, step 600 (its dark-mode
// mirror is step 400), which keeps >= 3:1 contrast on the tile in every accent. The bar
// colour is a class so it follows the accent; labels wear text colours, never the series
// colour. Other SVG attributes cannot read CSS variables, so those values switch here.
const COLORS = {
  light: { text: '#475569', axis: '#e2e8f0', cursor: '#f1f5f9', tip: '#ffffff' },
  dark: { text: '#cad5e2', axis: '#314158', cursor: '#1d293d', tip: '#0f172b' },
}

/** Square at the baseline, 4px rounded at the value end. */
function CategoryBar(props: unknown) {
  const { x, y, width, height } = props as { x: number; y: number; width: number; height: number }
  if (!width || width <= 0) return null
  const r = Math.min(4, width, height / 2)
  const d = `M${x},${y}H${x + width - r}Q${x + width},${y} ${x + width},${y + r}V${y + height - r}Q${x + width},${y + height} ${x + width - r},${y + height}H${x}Z`
  return <path d={d} className="fill-sky-600" />
}
const BAR_THICKNESS = 20 // <= 24px
const ROW_HEIGHT = 36

type Props = { period: PeriodTotal; currency: string }

export default function CategoryChart({ period, currency }: Props) {
  const c = COLORS[useTheme().dark ? 'dark' : 'light']
  const data = period.by_category.map((c) => ({ category: c.category, total: Number(c.total) }))
  if (data.length === 0) return null
  const format = (v: unknown) => money(String(v), currency)

  return (
    <figure>
      <div style={{ height: data.length * ROW_HEIGHT + 8 }} aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 4, right: 88, bottom: 4, left: 0 }}
          >
            {/* Every bar carries its value at the tip, so the value axis is not drawn. */}
            <XAxis type="number" hide domain={[0, 'dataMax']} />
            <YAxis
              type="category"
              dataKey="category"
              width={96}
              tickLine={false}
              axisLine={{ stroke: c.axis }}
              tick={{ fill: c.text, fontSize: 13 }}
            />
            <Tooltip
              cursor={{ fill: c.cursor }}
              formatter={(v) => [format(v), 'Spent']}
              contentStyle={{
                borderRadius: 8,
                borderColor: c.axis,
                background: c.tip,
                color: c.text,
                fontSize: 13,
              }}
            />
            <Bar
              dataKey="total"
              barSize={BAR_THICKNESS}
              shape={CategoryBar}
              isAnimationActive={false}
            >
              <LabelList
                dataKey="total"
                position="right"
                // no-break space: "3,740.94 kr" stays on one line
                formatter={(v: unknown) => format(v).replace(' ', ' ')}
                style={{ fill: c.text, fontSize: 13 }}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      {/* The same numbers as a table: readable without the chart and by screen readers. */}
      <figcaption className="sr-only">Spending by category</figcaption>
      <table className="mt-3 w-full text-sm">
        <caption className="sr-only">Spending by category, {currency}</caption>
        <thead className="sr-only">
          <tr>
            <th>Category</th>
            <th>Total</th>
          </tr>
        </thead>
        <tbody>
          {period.by_category.map((c) => (
            <tr key={c.category} className="border-t border-slate-100">
              <td className="py-1 capitalize">{c.category}</td>
              <td className="py-1 text-right tabular-nums">{money(c.total, currency)}</td>
            </tr>
          ))}
          <tr className="border-t border-slate-200 font-medium">
            <td className="py-1">Total</td>
            <td className="py-1 text-right tabular-nums">{money(period.total, currency)}</td>
          </tr>
        </tbody>
      </table>
    </figure>
  )
}
