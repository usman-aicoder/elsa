import {
  BellRing,
  CalendarDays,
  CalendarPlus,
  CalendarRange,
  Gift,
  HeartPulse,
  Mail,
  Newspaper,
  Receipt,
  ShoppingBasket,
  Sunrise,
  UtensilsCrossed,
  Wallet,
  type LucideIcon,
} from 'lucide-react'
import { useContext, type ReactNode } from 'react'
import { BareTiles } from './ui/bare'

export type Tone = 'water' | 'food' | 'move' | 'streak' | 'neutral'

/** A soft colour for the round icon of each kind of tile, so the home screen is easy to scan:
 * the same thing always gets the same colour. Anything not listed uses the accent. */
const TONES = new Map<LucideIcon, Tone>([
  [Sunrise, 'streak'],
  [CalendarDays, 'water'],
  [CalendarPlus, 'water'],
  [CalendarRange, 'water'],
  [UtensilsCrossed, 'food'],
  [ShoppingBasket, 'food'],
  [BellRing, 'move'],
  [Gift, 'food'],
  [Mail, 'water'],
  [Newspaper, 'neutral'],
  [Wallet, 'move'],
  [Receipt, 'move'],
  [HeartPulse, 'food'],
])

type Props = {
  title: string
  badge?: ReactNode
  icon?: LucideIcon
  tone?: Tone
  className?: string
  children: ReactNode
}

export default function Tile({ title, badge, icon: Icon, tone, className = '', children }: Props) {
  if (useContext(BareTiles)) {
    return (
      <section aria-label={title} className="@container min-w-0">
        {badge && <div className="mb-3 flex justify-end">{badge}</div>}
        {children}
      </section>
    )
  }
  const shade = tone ?? (Icon ? TONES.get(Icon) : undefined)
  return (
    <section
      aria-label={title}
      className={`surface @container min-w-0 rounded-[1.75rem] p-5 sm:p-6 ${className}`}
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2.5 text-base font-semibold tracking-tight text-slate-800">
          {Icon && (
            <span
              className={`grid size-8 place-items-center rounded-full ${
                shade ? `tone-${shade} tone-chip` : 'bg-sky-500/10 text-sky-700'
              }`}
            >
              <Icon className="size-4" aria-hidden="true" />
            </span>
          )}
          {title}
        </h2>
        {badge}
      </div>
      {children}
    </section>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="text-sm leading-relaxed text-slate-600">{children}</p>
}
