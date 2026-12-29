import { render, screen, within } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import BriefingTile from './BriefingTile'
import { dashboard as d } from '../test/fixtures'
import MoneyTile from './MoneyTile'
import RemindersTile from './RemindersTile'
import TodayTile from './TodayTile'
import WarningsBanner from './WarningsBanner'
import WeekTile from './WeekTile'

describe('TodayTile', () => {
  it('shows the Pi time, date and weather', () => {
    render(<TodayTile today={d.today} weather={d.weather} />)
    expect(screen.getByText('07:45')).toBeInTheDocument()
    expect(screen.getByText('Friday 30 October')).toBeInTheDocument()
    expect(screen.getByText('6°')).toBeInTheDocument()
    expect(screen.getByText(/Overcast in Stockholm/)).toBeInTheDocument()
    expect(screen.getByText('High 8° · Low 2° · Rain 80%')).toBeInTheDocument()
    expect(screen.queryByText(/Last updated/)).not.toBeInTheDocument()
  })

  it('says when the weather is old', () => {
    render(<TodayTile today={d.today} weather={{ ...d.weather!, stale: true }} />)
    expect(screen.getByText(/Last updated/)).toBeInTheDocument()
  })

  it('works without weather', () => {
    render(<TodayTile today={d.today} weather={null} />)
    expect(screen.getByText('Weather not available yet')).toBeInTheDocument()
  })
})

describe('RemindersTile', () => {
  it('lists reminders with times, overdue and done states', () => {
    render(<RemindersTile reminders={d.reminders} today={d.today.date} />)
    expect(screen.getByText('2 open')).toBeInTheDocument()
    expect(screen.getByText('Overdue · Thu 29 Oct')).toBeInTheDocument()
    expect(screen.getByText('07:30')).toBeInTheDocument()
    expect(screen.getByText('Water the plants')).toHaveClass('line-through')
    expect(screen.getByText('Put out the recycling')).not.toHaveClass('line-through')
  })

  it('has an empty state', () => {
    render(<RemindersTile reminders={[]} today={d.today.date} />)
    expect(screen.getByText('No reminders in the next 24 hours')).toBeInTheDocument()
  })

  it("marks tomorrow's reminders, and a repeating one can only be ticked on its day", () => {
    const water = d.reminders[2]
    const tomorrow = { ...water, day: '2026-10-31', done: false, can_tick: false }
    render(<RemindersTile reminders={[water, tomorrow]} today={d.today.date} onToggle={() => {}} />)
    const boxes = screen.getAllByRole('checkbox')
    expect(boxes[0]).toBeEnabled()
    expect(boxes[1]).toBeDisabled()
    expect(screen.getByText('Tomorrow')).toBeInTheDocument()
  })
})

describe('WeekTile', () => {
  it('shows 7 days with events and marks today', () => {
    render(<WeekTile week={d.week} today={d.today.date} />)
    const days = screen.getAllByRole('listitem').filter((li) => li.parentElement?.tagName === 'OL')
    expect(days).toHaveLength(7)
    expect(screen.getByRole('heading', { name: 'Week 44' })).toBeInTheDocument()
    const today = days.find((li) => li.getAttribute('aria-current') === 'date')!
    expect(within(today).getByText('Fri 30 Oct')).toBeInTheDocument()
    expect(within(today).getByText('Dentist')).toBeInTheDocument()
    expect(within(today).getByText('09:00–10:00')).toBeInTheDocument()
    expect(screen.getByText('All day')).toBeInTheDocument()
    expect(screen.queryByText('No events this week')).not.toBeInTheDocument()
  })

  it('has an empty state', () => {
    const empty = d.week.map((day) => ({ ...day, events: [] }))
    render(<WeekTile week={empty} today={d.today.date} />)
    expect(screen.getByText('No events this week')).toBeInTheDocument()
  })
})

const routed = (ui: ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>)

describe('MoneyTile', () => {
  it('shows week and month totals and categories', () => {
    routed(<MoneyTile money={d.money} />)
    expect(screen.getByText('562.50 kr')).toBeInTheDocument()
    expect(screen.getByText('2,544.80 kr')).toBeInTheDocument()
    const list = screen.getByRole('list', { name: 'This week by category' })
    expect(within(list).getByText('groceries')).toBeInTheDocument()
    expect(within(list).getByText('98 kr')).toBeInTheDocument()
  })

  it('has an empty state', () => {
    const none = {
      ...d.money,
      week: { ...d.money.week, total: '0', by_category: [] },
      month: { ...d.money.month, total: '0' },
    }
    routed(<MoneyTile money={none} />)
    expect(screen.getByText('Nothing spent this week')).toBeInTheDocument()
    expect(screen.getAllByText('0 kr')).toHaveLength(2)
  })

  it('compares with the same days last month and last week, in words', () => {
    routed(<MoneyTile money={d.money} />)
    // 2544.80 vs 2260.00 so far last month; 562.50 vs 702.00 so far last week
    expect(screen.getByText('13% more than last month')).toBeInTheDocument()
    expect(screen.getByText('20% less than last week')).toBeInTheDocument()
    expect(screen.getByText(/Busiest Wed 21 Oct/)).toBeInTheDocument()
  })

  it('says so when there is nothing to compare with', () => {
    routed(
      <MoneyTile money={{ ...d.money, prev_month_to_date: '0', prev_week_to_date: '562.5' }} />,
    )
    expect(screen.getByText('Nothing to compare with last month')).toBeInTheDocument()
    expect(screen.getByText('Same as last week')).toBeInTheDocument()
  })

  it('a big jump reads as a multiple', () => {
    routed(<MoneyTile money={{ ...d.money, prev_month_to_date: '199' }} />)
    expect(screen.getByText('12.8× last month')).toBeInTheDocument()
  })
})

describe('WarningsBanner', () => {
  it('is hidden when everything parsed', () => {
    const { container } = render(<WarningsBanner warnings={[]} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('lists bad lines', () => {
    render(
      <WarningsBanner
        warnings={[
          {
            file: 'calendar.md',
            line_no: 4,
            text: '- e-9999 | 2026-02-30 | all-day | Oops |',
            reason: "bad date '2026-02-30', expected YYYY-MM-DD",
          },
        ]}
      />,
    )
    expect(screen.getByText('1 line in your data files could not be read')).toBeInTheDocument()
    expect(screen.getByText('calendar.md:4')).toBeInTheDocument()
  })
})

describe('BriefingTile', () => {
  it('shows the three parts in order: weather, plans, then reminders and dinner', () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <BriefingTile briefing={d.briefing} />
      </QueryClientProvider>,
    )
    const parts = screen.getAllByTestId('briefing-part').map((p) => p.textContent)
    expect(parts).toEqual([
      'Good morning! A grey but dry day.',
      'You see the Dentist at Odenplan at 09:00.',
      'Remember: 07:30 Reminder: Put out the recycling. Tonight: Lentil soup.',
    ])
    expect(screen.queryByRole('list', { name: 'Today' })).not.toBeInTheDocument()
  })

  it('shows an older briefing, written before the parts, as before', () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <BriefingTile briefing={{ ...d.briefing!, parts: [] }} />
      </QueryClientProvider>,
    )
    expect(screen.getByText('Good morning! Dentist at 9, padel at 18:30.')).toBeInTheDocument()
    const today = screen.getByRole('list', { name: 'Today' })
    expect(
      within(today)
        .getAllByRole('listitem')
        .map((li) => li.textContent),
    ).toEqual(['•07:30 Reminder: Put out the recycling', '•09:00 Dentist, at Odenplan'])
    expect(screen.getByText('Tonight: Lentil soup.')).toBeInTheDocument()
  })
})
