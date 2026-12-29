import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { day, num } from './healthKinds'

// Recessive chrome: hairline grid one step off the card, muted axis text.
const GRID = 'var(--color-slate-200)'
const AXIS = 'var(--color-slate-300)'
const TICK = { fontSize: 12, fill: 'var(--color-slate-500)' }

type Point = { label: string; value: number; title: string }

function Tip({
  active,
  payload,
  unitLabel,
}: {
  active?: boolean
  payload?: { payload: Point }[]
  unitLabel: string
}) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  return (
    <div className="surface-strong rounded-xl px-3 py-2 text-xs shadow-lg">
      <p className="font-medium text-slate-800">{p.title}</p>
      <p className="text-slate-600">
        {num(p.value)} {unitLabel}
      </p>
    </div>
  )
}

/** One measure over the last seven days: one colour (the measure's own), thin columns from
 * one baseline, the goal as a labelled hairline. The numbers are also in a table below. */
export function WeekBars(props: {
  points: Point[]
  unitLabel: string
  goal?: number
  name: string
}) {
  const { points, unitLabel, goal, name } = props
  return (
    <figure>
      <div className="tone-mark h-60 w-full" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={points} margin={{ top: 16, right: 8, bottom: 0, left: -8 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="label" tick={TICK} tickLine={false} axisLine={{ stroke: AXIS }} />
            <YAxis
              tick={TICK}
              tickLine={false}
              axisLine={false}
              allowDecimals={false}
              width={56}
              // a no-break space, or the axis wraps "2 200" onto two lines
              tickFormatter={(v: number) =>
                v >= 10000 ? `${Math.round(v / 1000)}K` : num(v).replace(' ', ' ')
              }
            />
            <Tooltip
              cursor={{ fill: 'var(--color-slate-500)', fillOpacity: 0.08 }}
              content={<Tip unitLabel={unitLabel} />}
            />
            {goal != null && (
              <ReferenceLine
                y={goal}
                stroke="var(--color-slate-500)"
                strokeWidth={1}
                ifOverflow="extendDomain"
                label={{
                  value: `goal ${num(goal).replace(' ', ' ')}`,
                  position: 'insideTopRight',
                  ...TICK,
                }}
              />
            )}
            <Bar
              dataKey="value"
              fill="currentColor"
              radius={[4, 4, 0, 0]}
              maxBarSize={24}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-slate-600 hover:text-slate-800">
          Show the numbers
        </summary>
        <table className="mt-2 w-full text-left tabular-nums">
          <caption className="sr-only">
            {name}, last 7 days ({unitLabel})
          </caption>
          <tbody>
            {points.map((p) => (
              <tr key={p.title} className="border-t border-slate-200/70">
                <th scope="row" className="py-1 font-normal text-slate-600">
                  {p.title}
                </th>
                <td className="py-1 text-right text-slate-800">
                  {num(p.value)} {unitLabel}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  )
}

/** Weight or blood sugar over time: a 2px line in neutral ink, the goal as a hairline, a
 * target range as a light band. */
export function Trend(props: {
  points: { day: string; value: string }[]
  unitLabel: string
  line?: number
  band?: [number, number]
}) {
  const data = props.points.map((p) => ({
    label: day(p.day),
    title: day(p.day),
    value: Number(p.value),
  }))
  return (
    <div className="h-36 w-full" aria-hidden="true">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -12 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="label" tick={TICK} tickLine={false} axisLine={{ stroke: AXIS }} />
          <YAxis
            domain={['auto', 'auto']}
            tick={TICK}
            tickLine={false}
            axisLine={false}
            width={40}
          />
          <Tooltip content={<Tip unitLabel={props.unitLabel} />} />
          {props.band && (
            <ReferenceArea
              y1={props.band[0]}
              y2={props.band[1]}
              fill="var(--hc-move)"
              fillOpacity={0.1}
            />
          )}
          {props.line != null && (
            <ReferenceLine
              y={props.line}
              stroke="var(--color-slate-500)"
              strokeWidth={1}
              ifOverflow="extendDomain"
              label={{ value: `goal ${num(props.line)}`, position: 'insideTopRight', ...TICK }}
            />
          )}
          <Line
            type="monotone"
            dataKey="value"
            stroke="var(--color-slate-700)"
            strokeWidth={2}
            strokeLinecap="round"
            strokeLinejoin="round"
            dot={{
              r: 4,
              strokeWidth: 2,
              stroke: 'var(--surface-strong)',
              fill: 'var(--color-slate-700)',
            }}
            activeDot={{ r: 5 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
