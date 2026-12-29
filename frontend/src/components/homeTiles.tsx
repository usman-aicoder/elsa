import {
  BellRing,
  CalendarDays,
  Cpu,
  Mail,
  Newspaper,
  Sunrise,
  UtensilsCrossed,
  Wallet,
  type LucideIcon,
} from 'lucide-react'
import type { ReactNode } from 'react'
import type { Dashboard, Status, TileId } from '../api/client'
import BriefingTile from './BriefingTile'
import DinnerTile from './DinnerTile'
import MailTile from './MailTile'
import MoneyTile from './MoneyTile'
import NewsTile from './NewsTile'
import RemindersTile from './RemindersTile'
import SystemTile from './SystemTile'
import WeekTile from './WeekTile'

/** Every tile the home screen can show; Settings decides where each one goes. */
export const TILES: Record<TileId, { label: string; icon: LucideIcon; wide?: boolean }> = {
  briefing: { label: 'Briefing', icon: Sunrise },
  week: { label: 'This week', icon: CalendarDays, wide: true },
  dinner: { label: 'Food today', icon: UtensilsCrossed },
  reminders: { label: 'Reminders', icon: BellRing },
  news: { label: 'News', icon: Newspaper },
  mail: { label: 'Mail', icon: Mail },
  system: { label: 'System', icon: Cpu },
  money: { label: 'Expenses', icon: Wallet, wide: true },
}

export type TileContext = {
  d: Dashboard
  status: { data?: Status; isPending: boolean; isError: boolean }
  onToggleReminder: (id: string, done: boolean) => void
}

export function renderTile(id: TileId, { d, status, onToggleReminder }: TileContext): ReactNode {
  switch (id) {
    case 'money':
      return <MoneyTile money={d.money} budget={d.budget} />
    case 'reminders':
      return (
        <RemindersTile reminders={d.reminders} today={d.today.date} onToggle={onToggleReminder} />
      )
    case 'briefing':
      return <BriefingTile briefing={d.briefing} />
    case 'week':
      return <WeekTile week={d.week} today={d.today.date} />
    case 'dinner':
      return <DinnerTile dinner={d.briefing?.dinner ?? null} today={d.today.date} />
    case 'news':
      return <NewsTile news={d.news} />
    case 'mail':
      return <MailTile />
    case 'system':
      return (
        <SystemTile status={status.data} isLoading={status.isPending} isOffline={status.isError} />
      )
  }
}
