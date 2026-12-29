import { addMonths, endOfMonth, format, parseISO, startOfMonth } from 'date-fns'

/** month is "yyyy-MM" */
export function monthRange(month: string): { from: string; to: string } {
  const first = parseISO(`${month}-01`)
  return {
    from: format(startOfMonth(first), 'yyyy-MM-dd'),
    to: format(endOfMonth(first), 'yyyy-MM-dd'),
  }
}

export function shiftMonth(month: string, by: number): string {
  return format(addMonths(parseISO(`${month}-01`), by), 'yyyy-MM')
}
