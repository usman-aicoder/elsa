import { LayoutGrid, MonitorSmartphone, Settings } from 'lucide-react'
import { useState } from 'react'
import { Link, NavLink } from 'react-router'
import { PAGES, type Page } from './pages'
import Sheet from './ui/Sheet'

const MORE: Page[] = [
  ...PAGES.filter((p) => !p.phone),
  { to: '/display', label: 'Display', icon: MonitorSmartphone, phone: false },
  { to: '/settings', label: 'Settings', icon: Settings, phone: false },
]

/**
 * The navigation below wide screens: a floating bar at the bottom on phones (thumb reach), a
 * pill in the header on tablets, each with the main pages and "More" for the rest (all of
 * them did not fit in the header). From xl the sidebar (SideNav) shows every page.
 */
export default function MainNav() {
  const [more, setMore] = useState(false)
  return (
    <>
      <nav
        aria-label="Main"
        className="surface-strong fixed inset-x-3 bottom-[max(0.75rem,env(safe-area-inset-bottom))] z-30 rounded-[1.5rem] p-1.5 md:static md:inset-auto md:rounded-full md:p-1 xl:hidden"
      >
        <ul className="flex items-stretch justify-between md:justify-start md:gap-0.5">
          {PAGES.map(({ to, label, icon: Icon, phone }) => (
            <li key={to} className={phone ? 'flex-1 md:flex-none' : 'hidden'}>
              <NavLink
                to={to}
                end
                className={({ isActive }) =>
                  `flex flex-col items-center gap-0.5 rounded-2xl px-2 py-1.5 text-[11px] font-medium transition md:flex-row md:gap-2 md:rounded-full md:px-3.5 md:py-2 md:text-sm ${
                    isActive
                      ? 'bg-slate-900 text-white shadow-sm'
                      : 'text-slate-600 hover:bg-slate-900/5 hover:text-slate-900'
                  }`
                }
              >
                <Icon className="size-5 md:hidden xl:block xl:size-4" aria-hidden="true" />
                {label}
              </NavLink>
            </li>
          ))}
          <li className="flex-1 md:flex-none">
            <button
              type="button"
              onClick={() => setMore(true)}
              className="flex w-full flex-col items-center gap-0.5 rounded-2xl px-2 py-1.5 text-[11px] font-medium text-slate-600 md:flex-row md:gap-2 md:rounded-full md:px-3.5 md:py-2 md:text-sm md:hover:bg-slate-900/5 md:hover:text-slate-900"
            >
              <LayoutGrid className="size-5 md:hidden" aria-hidden="true" />
              More
            </button>
          </li>
        </ul>
      </nav>
      <Sheet open={more} onClose={() => setMore(false)} title="More">
        <ul className="grid grid-cols-3 gap-3">
          {MORE.map(({ to, label, icon: Icon }) => (
            <li key={to}>
              <Link
                to={to}
                onClick={() => setMore(false)}
                className="flex flex-col items-center gap-2 rounded-2xl bg-slate-900/[0.04] px-2 py-4 text-sm font-medium text-slate-700 hover:bg-slate-900/[0.08]"
              >
                <Icon className="size-6 text-sky-700" aria-hidden="true" />
                {label}
              </Link>
            </li>
          ))}
        </ul>
      </Sheet>
    </>
  )
}
