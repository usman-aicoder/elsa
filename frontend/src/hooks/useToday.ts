import { format } from 'date-fns'
import { useDashboard } from './useDashboard'

/** Today's date and currency as the Pi sees them; the browser's date only until it loads. */
export function useToday(): { today: string; currency: string } {
  const d = useDashboard().data
  return {
    today: d?.today.date ?? format(new Date(), 'yyyy-MM-dd'),
    currency: d?.money.currency ?? 'SEK',
  }
}
