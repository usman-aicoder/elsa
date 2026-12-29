import {
  BellRing,
  CalendarDays,
  HeartPulse,
  House,
  Newspaper,
  NotebookPen,
  ShoppingBasket,
  UsersRound,
  UtensilsCrossed,
  Wallet,
  type LucideIcon,
} from 'lucide-react'

export type Page = { to: string; label: string; icon: LucideIcon; phone: boolean }

// `phone`: in the bar on phones and tablets. The rest are under "More" until the screen is
// wide enough (xl) for the sidebar, which shows every page. Ask is the chat bubble in the corner, not a page.
export const PAGES: Page[] = [
  { to: '/', label: 'Home', icon: House, phone: true },
  { to: '/calendar', label: 'Calendar', icon: CalendarDays, phone: true },
  { to: '/expenses', label: 'Expenses', icon: Wallet, phone: true },
  { to: '/reminders', label: 'Reminders', icon: BellRing, phone: false },
  { to: '/notes', label: 'Notes', icon: NotebookPen, phone: false },
  { to: '/circles', label: 'Circles', icon: UsersRound, phone: true },
  { to: '/food', label: 'Food', icon: UtensilsCrossed, phone: false },
  { to: '/groceries', label: 'Groceries', icon: ShoppingBasket, phone: false },
  { to: '/health', label: 'Health', icon: HeartPulse, phone: false },
  { to: '/news', label: 'News', icon: Newspaper, phone: false },
]
