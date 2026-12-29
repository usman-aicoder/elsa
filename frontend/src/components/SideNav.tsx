import { MonitorSmartphone, Settings, Sprout } from 'lucide-react'
import { Link, NavLink } from 'react-router'
import { PAGES } from './pages'

const EXTRA = [
  { to: '/display', label: 'Display', icon: MonitorSmartphone },
  { to: '/settings', label: 'Settings', icon: Settings },
]

const link =
  'sidebar-link flex items-center gap-3 rounded-2xl px-3.5 py-2.5 text-sm font-medium transition'

/** The sidebar on wide screens (xl and up): every page, then Display and Settings, and a
 * short line at the bottom. Below xl the header pill and the phone bar are used instead. */
export default function SideNav({ ticker }: { ticker: boolean }) {
  return (
    <aside
      className={`sidebar sticky hidden w-60 shrink-0 flex-col rounded-[2rem] p-4 xl:flex ${
        ticker ? 'top-14 h-[calc(100vh-4.5rem)]' : 'top-6 h-[calc(100vh-3rem)]'
      }`}
    >
      <Link
        to="/"
        className="mb-6 mt-2 px-3 text-lg font-semibold uppercase tracking-[0.28em] sidebar-title"
      >
        Elsa
      </Link>
      <nav aria-label="Pages" className="min-h-0 flex-1 overflow-y-auto [scrollbar-width:none]">
        <ul className="space-y-1">
          {PAGES.map(({ to, label, icon: Icon }) => (
            <li key={to}>
              <NavLink to={to} end={to === '/'} className={link}>
                <Icon className="size-[18px]" aria-hidden="true" />
                {label}
              </NavLink>
            </li>
          ))}
        </ul>
        <ul className="mt-4 space-y-1 border-t border-white/10 pt-4">
          {EXTRA.map(({ to, label, icon: Icon }) => (
            <li key={to}>
              <NavLink to={to} className={link}>
                <Icon className="size-[18px]" aria-hidden="true" />
                {label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <div className="mt-4 border-t border-white/10 px-3 pt-5 text-center">
        <p className="font-display text-base italic leading-snug sidebar-title opacity-90">
          Keep it simple,
          <br />
          one day at a time.
        </p>
        <Sprout className="mx-auto mt-3 size-5 text-[#f2c879]" aria-hidden="true" />
      </div>
    </aside>
  )
}
