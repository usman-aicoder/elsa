import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Tone } from '../Tile'

/** Painted hills along the bottom of a tile, in the tile's own tone: decoration only. */
function Hills() {
  return (
    <svg
      viewBox="0 0 200 60"
      preserveAspectRatio="none"
      className="tone-mark pointer-events-none absolute inset-x-0 bottom-0 h-14 w-full"
      aria-hidden="true"
    >
      <path
        d="M0 34 C28 20 52 28 80 19 C110 9 142 24 200 14 V60 H0 Z"
        fill="currentColor"
        opacity="0.14"
      />
      <path
        d="M0 44 C40 31 72 42 106 33 C140 25 166 38 200 31 V60 H0 Z"
        fill="currentColor"
        opacity="0.22"
      />
      <path
        d="M0 53 C36 45 76 53 120 47 C150 43 176 49 200 46 V60 H0 Z"
        fill="currentColor"
        opacity="0.34"
      />
    </svg>
  )
}

export type Stat = {
  label: string
  value: ReactNode
  unit?: string
  icon: LucideIcon
  tone: Tone
  foot?: ReactNode
  /** a progress bar: how far `value` is towards a goal */
  meter?: { value: number; goal: number }
}

/** A stat tile: label, one figure (sans, not tabular), an optional unit, meter and a short
 * line below; a soft wash of its tone and painted hills along the bottom. */
export default function StatTile({ label, value, unit, icon: Icon, tone, foot, meter }: Stat) {
  const pct =
    meter && meter.goal > 0 ? Math.min(100, Math.round((meter.value / meter.goal) * 100)) : 0
  return (
    <div
      role="group"
      aria-label={label}
      className={`surface tone-${tone} tone-card relative min-w-0 overflow-hidden rounded-3xl p-4 pb-12 sm:p-5 sm:pb-14`}
    >
      <Hills />
      <div className="relative">
        <span className="tone-chip grid size-10 place-items-center rounded-2xl" aria-hidden="true">
          <Icon className="size-5" />
        </span>
        <p className="mt-3 text-sm font-medium text-slate-600">{label}</p>
        <p className="mt-0.5 truncate text-3xl font-semibold tracking-tight text-slate-900">
          {value}
          {unit && (
            <span className="ml-1.5 text-base font-medium tracking-normal text-slate-500">
              {unit}
            </span>
          )}
        </p>
        {meter && (
          <div
            className="tone-track mt-3 h-2 w-full overflow-hidden rounded-full"
            aria-hidden="true"
          >
            <div className="tone-fill h-2 rounded-full" style={{ width: `${pct}%` }} />
          </div>
        )}
        {foot && <p className="mt-2 text-xs leading-snug text-slate-600">{foot}</p>}
      </div>
    </div>
  )
}

const TONES: Tone[] = ['water', 'food', 'move', 'streak']

/** A row of stat tiles (two on a phone, up to four across). Tones go round in a fixed order
 * when a stat does not name its own. */
export function StatRow({
  stats,
  label = 'At a glance',
}: {
  stats: (Omit<Stat, 'tone'> & { tone?: Tone })[]
  label?: string
}) {
  return (
    <section
      aria-label={label}
      className={`mb-5 grid grid-cols-2 gap-4 sm:mb-6 ${stats.length >= 4 ? 'lg:grid-cols-4' : 'lg:grid-cols-3'}`}
    >
      {stats.map((s, i) => (
        <StatTile key={s.label} {...s} tone={s.tone ?? TONES[i % TONES.length]} />
      ))}
    </section>
  )
}

/** The short line at the end of a page, like a closing thought. */
export function Motto({ icon: Icon, children }: { icon: LucideIcon; children: ReactNode }) {
  return (
    <div className="mt-8 flex justify-center">
      <p className="surface-strong inline-flex items-center gap-3 rounded-full px-6 py-3 text-slate-700">
        <Icon className="size-5 text-sky-700" aria-hidden="true" />
        <span className="font-display text-lg italic">{children}</span>
      </p>
    </div>
  )
}
