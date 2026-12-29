import { errorMessage } from '../api/client'
import {
  isValidDate,
  validateEvent,
  validateExpense,
  validateNote,
  validateReminder,
  type EventValues,
} from './validate'

const event: EventValues = {
  date: '2026-11-03',
  allDay: false,
  start: '08:00',
  end: '09:00',
  title: 'Gym',
  place: '',
}
const categories = ['groceries', 'transport']

describe('dates', () => {
  it.each(['2026-11-03', '2028-02-29'])('accepts %s', (d) => expect(isValidDate(d)).toBe(true))
  it.each(['2026-02-30', '2026-13-01', '30/10/2026', '', '2027-02-29'])('rejects %s', (d) =>
    expect(isValidDate(d)).toBe(false),
  )
})

describe('validateEvent', () => {
  it('accepts a valid event', () => expect(validateEvent(event)).toEqual({}))
  it('rejects an empty title', () =>
    expect(validateEvent({ ...event, title: '   ' }).title).toBe('Title is required'))
  it('rejects a bad date', () =>
    expect(validateEvent({ ...event, date: '2026-02-30' }).date).toBe('Enter a valid date'))
  it('rejects "|" in the title', () =>
    expect(validateEvent({ ...event, title: 'A | B' }).title).toMatch(/must not contain/))
  it('needs a start time unless all day', () => {
    expect(validateEvent({ ...event, start: '' }).start).toBeDefined()
    expect(validateEvent({ ...event, start: '', end: '', allDay: true })).toEqual({})
  })
  it('rejects an end before the start', () =>
    expect(validateEvent({ ...event, end: '07:00' }).end).toBe('End time must be after start time'))
})

describe('validateExpense', () => {
  const ok = { date: '2026-10-30', amount: '240', category: 'groceries', note: '' }
  it('accepts valid amounts, including a decimal comma', () => {
    expect(validateExpense(ok, categories)).toEqual({})
    expect(validateExpense({ ...ok, amount: '49,50' }, categories)).toEqual({})
  })
  it('rejects a negative amount', () =>
    expect(validateExpense({ ...ok, amount: '-5' }, categories).amount).toBe(
      'Amount must be more than 0',
    ))
  it('rejects zero, text and too many decimals', () => {
    expect(validateExpense({ ...ok, amount: '0' }, categories).amount).toBeDefined()
    expect(validateExpense({ ...ok, amount: 'abc' }, categories).amount).toMatch(/number/)
    expect(validateExpense({ ...ok, amount: '1.234' }, categories).amount).toMatch(/2 decimals/)
  })
  it('rejects a bad date', () =>
    expect(validateExpense({ ...ok, date: '2026-02-30' }, categories).date).toBeDefined())
  it('rejects a missing or unknown category', () => {
    expect(validateExpense({ ...ok, category: '' }, categories).category).toBe('Choose a category')
    expect(validateExpense({ ...ok, category: 'gadgets' }, categories).category).toBeDefined()
  })
})

describe('validateReminder', () => {
  it('needs a date for one-off and a time for repeating reminders', () => {
    const base = { kind: 'once' as const, date: '', weekday: '0', time: '', text: 'Call' }
    expect(validateReminder(base).date).toBeDefined()
    expect(validateReminder({ ...base, date: '2026-10-31' })).toEqual({})
    expect(validateReminder({ ...base, kind: 'daily' }).time).toBeDefined()
    expect(validateReminder({ ...base, kind: 'weekly', time: '07:30' })).toEqual({})
  })
  it('rejects empty text', () =>
    expect(
      validateReminder({ kind: 'daily', date: '', weekday: '0', time: '08:00', text: '' }).text,
    ).toBe('Text is required'))
})

it('validateNote rejects empty text', () =>
  expect(validateNote({ text: ' ' }).text).toBe('Note is required'))

describe('errorMessage', () => {
  it('passes plain messages through', () =>
    expect(errorMessage("unknown category 'gadgets'", 422)).toBe("unknown category 'gadgets'"))
  it('turns FastAPI field errors into one sentence', () =>
    expect(
      errorMessage([{ loc: ['body', 'amount'], msg: 'Input should be greater than 0' }], 422),
    ).toBe('amount: Input should be greater than 0'))
  it('strips the "Value error" prefix', () =>
    expect(errorMessage([{ loc: ['body'], msg: 'Value error, title is required' }], 422)).toBe(
      'title is required',
    ))
})
