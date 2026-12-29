/**
 * Quick checks in the browser so obvious mistakes are caught before sending.
 * The backend validates everything again; its message is shown if it disagrees.
 */
export type Errors = Record<string, string>

export function isValidDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const [y, m, d] = value.split('-').map(Number)
  const date = new Date(Date.UTC(y, m - 1, d))
  return date.getUTCFullYear() === y && date.getUTCMonth() === m - 1 && date.getUTCDate() === d
}

export const isValidTime = (value: string) => /^([01]\d|2[0-3]):[0-5]\d$/.test(value)

function text(errors: Errors, field: string, value: string, label: string, max: number) {
  const v = value.trim()
  if (!v) errors[field] = `${label} is required`
  else if (v.length > max) errors[field] = `${label} must be at most ${max} characters`
}

function noPipe(errors: Errors, field: string, value: string, label: string) {
  if (!errors[field] && value.includes('|')) errors[field] = `${label} must not contain "|"`
}

export type EventValues = {
  date: string
  allDay: boolean
  start: string
  end: string
  title: string
  place: string
}

export function validateEvent(v: EventValues): Errors {
  const e: Errors = {}
  if (!isValidDate(v.date)) e.date = 'Enter a valid date'
  text(e, 'title', v.title, 'Title', 100)
  noPipe(e, 'title', v.title, 'Title')
  noPipe(e, 'place', v.place, 'Place')
  if (!v.allDay) {
    if (!isValidTime(v.start)) e.start = 'Enter a start time, or tick "All day"'
    if (v.end && !isValidTime(v.end)) e.end = 'Enter a valid end time'
    else if (v.end && isValidTime(v.start) && v.end <= v.start)
      e.end = 'End time must be after start time'
  }
  return e
}

export type ReminderValues = {
  kind: 'once' | 'daily' | 'weekly'
  date: string
  weekday: string
  time: string
  text: string
}

export function validateReminder(v: ReminderValues): Errors {
  const e: Errors = {}
  text(e, 'text', v.text, 'Text', 200)
  if (v.kind === 'once' && !isValidDate(v.date)) e.date = 'Enter a valid date'
  if (v.kind === 'weekly' && !/^[0-6]$/.test(v.weekday)) e.weekday = 'Choose a weekday'
  if (v.kind === 'once' ? v.time !== '' && !isValidTime(v.time) : !isValidTime(v.time))
    e.time = 'Enter a valid time'
  return e
}

export type ExpenseValues = { date: string; amount: string; category: string; note: string }

export function validateExpense(v: ExpenseValues, categories: string[]): Errors {
  const e: Errors = {}
  if (!isValidDate(v.date)) e.date = 'Enter a valid date'
  const amount = v.amount.trim().replace(',', '.')
  if (!amount) e.amount = 'Amount is required'
  else if (!/^-?\d+(\.\d+)?$/.test(amount)) e.amount = 'Enter a number, e.g. 240 or 49.50'
  else if (Number(amount) <= 0) e.amount = 'Amount must be more than 0'
  else if (!/^\d+(\.\d{1,2})?$/.test(amount)) e.amount = 'Use at most 2 decimals'
  if (!v.category) e.category = 'Choose a category'
  else if (categories.length > 0 && !categories.includes(v.category))
    e.category = 'Unknown category'
  if (v.note.length > 100) e.note = 'Note must be at most 100 characters'
  return e
}

export function validateNote(v: { text: string }): Errors {
  const e: Errors = {}
  text(e, 'text', v.text, 'Note', 500)
  return e
}
