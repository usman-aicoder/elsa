import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import type { CalendarEvent, CirclesOut, Occasion, UpcomingDate } from '../api/client'
import DatesBanner from '../components/DatesBanner'
import DatesTile from '../components/DatesTile'
import { dashboard } from '../test/fixtures'
import CalendarPage from './CalendarPage'

// A trip made in Circles, as the Pi's calendar route returns it, next to an ordinary event.
const EVENTS: CalendarEvent[] = [
  {
    id: 'e-7f3a',
    date: '2026-10-30',
    all_day: false,
    start: '09:00:00',
    end: '10:00:00',
    title: 'Dentist',
    place: 'Odenplan',
    source: 'calendar',
    category: '',
    people: [],
    note: '',
  },
  {
    id: 'v-0001',
    date: '2026-10-31',
    all_day: true,
    start: null,
    end: null,
    title: 'Trip to Lahore',
    place: 'Lahore',
    source: 'circles',
    category: 'travel',
    people: ['Sara Khan', 'Omar Farooq'],
    note: 'Bring gifts',
  },
]

const CIRCLES: CirclesOut = {
  circles: [],
  people: [
    { id: 'p-0001', name: 'Omar Farooq', birthday: '', phone: '', circles: [], note: '' },
    { id: 'p-0002', name: 'Sara Khan', birthday: '', phone: '', circles: [], note: '' },
  ],
  events: [
    {
      id: 'v-0001',
      category: 'travel',
      title: 'Trip to Lahore',
      date: '2026-10-31',
      time: null,
      place: 'Lahore',
      people: ['p-0002', 'p-0001'],
      note: 'Bring gifts',
    },
  ],
}

// Birthdays and important dates, as /api/calendar/dates returns them
const OCCASIONS: Occasion[] = [
  { label: 'Wedding anniversary', date: '2026-10-20', turns: 11, kind: 'date' },
  { label: "Sara Khan's birthday", date: '2026-10-31', turns: 36, kind: 'birthday' },
]

const calls: { method: string; url: string; body?: unknown }[] = []

function serve() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      if (method !== 'GET') {
        const body = init?.body ? JSON.parse(String(init.body)) : undefined
        calls.push({ method, url, body })
        return new Response(
          method === 'DELETE' ? null : JSON.stringify({ id: 'v-0001', ...body }),
          {
            status: method === 'DELETE' ? 204 : 200,
          },
        )
      }
      if (url === '/api/dashboard') return new Response(JSON.stringify(dashboard))
      if (url.startsWith('/api/calendar?')) return new Response(JSON.stringify(EVENTS))
      if (url.startsWith('/api/calendar/dates?')) return new Response(JSON.stringify(OCCASIONS))
      if (url === '/api/circles') return new Response(JSON.stringify(CIRCLES))
      return new Response(JSON.stringify({ detail: 'Not Found' }), { status: 404 })
    }),
  )
}

function wrap(node: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{node}</MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  calls.length = 0
  serve()
})
afterEach(() => vi.unstubAllGlobals())

describe('birthdays and important dates in the calendar', () => {
  it('shows them on their day, also on a day without events', async () => {
    wrap(<CalendarPage />)
    const day = await screen.findByRole('region', { name: 'Saturday 31 October' })
    expect(within(day).getByText("Sara Khan's birthday")).toBeInTheDocument()
    expect(within(day).getByText('turns 36')).toBeInTheDocument()
    expect(within(day).getByText('Trip to Lahore')).toBeInTheDocument()
    const quiet = screen.getByRole('region', { name: 'Tuesday 20 October' })
    expect(within(quiet).getByText('Wedding anniversary')).toBeInTheDocument()
    expect(within(quiet).getByText('11 years')).toBeInTheDocument()
    expect(within(quiet).queryByRole('button')).toBeNull() // changed in Circles or Settings
    expect(screen.getByText(/^2 events and 2 special days in/)).toBeInTheDocument()
  })
})

describe('Circles events in the calendar', () => {
  it('shows who joins, the kind and the note', async () => {
    wrap(<CalendarPage />)
    const day = await screen.findByRole('region', { name: 'Saturday 31 October' })
    expect(within(day).getByText('Trip to Lahore')).toBeInTheDocument()
    expect(within(day).getByText('Travel')).toBeInTheDocument()
    expect(within(day).getByText('With Sara Khan, Omar Farooq')).toBeInTheDocument()
    expect(within(day).getByText('Bring gifts')).toBeInTheDocument()
  })

  it('edits it with the Circles form and saves to Circles', async () => {
    wrap(<CalendarPage />)
    const day = await screen.findByRole('region', { name: 'Saturday 31 October' })
    fireEvent.click(within(day).getByRole('button', { name: 'Edit Trip to Lahore' }))
    const form = await screen.findByRole('form', { name: 'Edit event' })
    expect(within(form).getByRole('button', { name: 'Sara Khan' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    fireEvent.change(within(form).getByLabelText('Time'), { target: { value: '07:45' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toMatchObject({
      method: 'PUT',
      url: '/api/circles/events/v-0001',
      body: { time: '07:45', people: ['p-0002', 'p-0001'], category: 'travel' },
    })
  })

  it('deletes it through Circles, and an ordinary event through the calendar', async () => {
    wrap(<CalendarPage />)
    const day = await screen.findByRole('region', { name: 'Saturday 31 October' })
    fireEvent.click(within(day).getByRole('button', { name: 'Delete Trip to Lahore' }))
    fireEvent.click(within(day).getByRole('button', { name: 'Yes, delete' }))
    const friday = screen.getByRole('region', { name: 'Friday 30 October' })
    fireEvent.click(within(friday).getByRole('button', { name: 'Delete Dentist' }))
    fireEvent.click(within(friday).getByRole('button', { name: 'Yes, delete' }))
    await waitFor(() => expect(calls).toHaveLength(2))
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual([
      'DELETE /api/circles/events/v-0001',
      'DELETE /api/calendar/events/e-7f3a',
    ])
  })
})

describe('Circles events in the important dates', () => {
  const trip: UpcomingDate = {
    label: 'Trip to Lahore',
    date: '2026-11-20',
    days: 21,
    turns: null,
    category: 'travel',
    people: ['Sara Khan', 'Omar Farooq'],
  }

  it('lists who joins', () => {
    wrap(<DatesTile dates={[trip]} />)
    expect(screen.getByText(/with Sara Khan, Omar Farooq/)).toBeInTheDocument()
  })

  it('puts the nearest one in the banner', () => {
    localStorage.clear()
    wrap(<DatesBanner dates={[trip]} days={30} />)
    const banner = screen.getByRole('region', { name: 'Important date' })
    expect(within(banner).getByText('Trip to Lahore')).toBeInTheDocument()
    expect(within(banner).getByText('With Sara Khan, Omar Farooq')).toBeInTheDocument()
  })
})
