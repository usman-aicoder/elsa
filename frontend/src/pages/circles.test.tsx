import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import type { CirclesOut } from '../api/client'
import { birthdayInfo, birthdayWhen, initials, telHref } from '../circles'
import { dashboard } from '../test/fixtures'
import CirclesPage from './CirclesPage'

const DATA: CirclesOut = {
  circles: [
    { id: 'c-0001', name: 'Family', slot: 1, count: 1 },
    { id: 'c-0002', name: 'Friends', slot: 2, count: 1 },
    { id: 'c-0003', name: 'Colleagues', slot: 3, count: 0 },
  ],
  people: [
    {
      id: 'p-0001',
      name: 'Omar Farooq',
      birthday: '11-05',
      phone: '',
      circles: ['c-0002'],
      note: '',
    },
    {
      id: 'p-0002',
      name: 'Sara Khan',
      birthday: '1990-11-12',
      phone: '+46 (0)70-123 45 67',
      circles: ['c-0001'],
      note: 'Loves tulips',
    },
    { id: 'p-0003', name: 'Yusuf', birthday: '', phone: '', circles: [], note: '' },
  ],
  events: [
    {
      id: 'v-0001',
      category: 'travel',
      title: 'Trip to Lahore',
      date: '2026-12-20',
      time: null,
      place: 'Lahore',
      people: ['p-0002', 'p-0001'],
      note: 'Bring gifts',
    },
    {
      id: 'v-0002',
      category: 'visit',
      title: '',
      date: null,
      time: null,
      place: '',
      people: ['p-0002'],
      note: '',
    },
  ],
}

const calls: { method: string; url: string; body?: unknown }[] = []

function serve(circles: CirclesOut | null = DATA) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      if (method !== 'GET') {
        const body = init?.body ? JSON.parse(String(init.body)) : undefined
        calls.push({ method, url, body })
        return new Response(JSON.stringify({ id: 'c-0009', name: 'New', slot: 4, ...body }), {
          status: method === 'POST' ? 201 : 200,
        })
      }
      if (url === '/api/dashboard') return new Response(JSON.stringify(dashboard))
      if (url === '/api/circles' && circles) return new Response(JSON.stringify(circles))
      return new Response(JSON.stringify({ detail: 'Not Found' }), { status: 404 })
    }),
  )
}

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <CirclesPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  calls.length = 0
})
afterEach(() => vi.unstubAllGlobals())

describe('circle helpers', () => {
  it('makes initials, dial links and birthday lines', () => {
    expect(initials('Sara Khan')).toBe('SK')
    expect(initials('  yusuf ')).toBe('Y')
    expect(initials('Anna Maria Lind')).toBe('AL')
    expect(telHref('+46 (0)70-123 45 67')).toBe('tel:+460701234567')
    const sara = birthdayInfo('1990-11-12', '2026-10-30')!
    expect(sara).toEqual({ label: '12 November 1990', days: 13, turns: 36 })
    expect(birthdayWhen(sara)).toBe('Turns 36 in 13 days')
    expect(birthdayWhen(birthdayInfo('10-30', '2026-10-30')!)).toBe('Birthday today')
    expect(birthdayInfo('10-29', '2026-10-30')!.days).toBe(364)
    expect(birthdayInfo('02-29', '2026-02-27')!.days).toBe(1) // kept on the 28th
  })
})

describe('Circles page', () => {
  it('lists people and circles with their counts, and filters', async () => {
    serve()
    show()
    expect(await screen.findByRole('button', { name: 'Family, 1 person' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Colleagues, 0 people' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'New circle' })).toBeInTheDocument()
    const people = screen.getByRole('list', { name: 'People' })
    expect(within(people).getAllByRole('listitem')).toHaveLength(3)
    expect(screen.getByText(/3 people in 3 circles/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /^Not in a circle/ }))
    expect(within(people).getAllByRole('listitem')).toHaveLength(1)
    fireEvent.click(screen.getByRole('button', { name: /^All/ }))
    fireEvent.change(screen.getByRole('searchbox', { name: 'Search people' }), {
      target: { value: 'sar' },
    })
    expect(within(people).getAllByRole('listitem')).toHaveLength(1)
  })

  it('adds the selected people to a tapped circle', async () => {
    serve()
    show()
    fireEvent.click(await screen.findByRole('button', { name: 'Select Sara Khan' }))
    fireEvent.click(screen.getByRole('button', { name: 'Select Yusuf' }))
    fireEvent.click(screen.getByRole('button', { name: 'Add 2 to Friends' }))
    await waitFor(() => expect(calls).toHaveLength(2))
    expect(calls).toEqual([
      { method: 'PUT', url: '/api/people/p-0002/circles', body: { add: 'c-0002' } },
      { method: 'PUT', url: '/api/people/p-0003/circles', body: { add: 'c-0002' } },
    ])
    expect(screen.queryByRole('region', { name: 'Selected people' })).toBeNull()
  })

  it('shows a person with call and message links', async () => {
    serve()
    show()
    fireEvent.click(await screen.findByRole('button', { name: /^Sara Khan/ }))
    const sheet = await screen.findByRole('dialog', { name: 'Sara Khan' })
    expect(within(sheet).getByText('12 November 1990')).toBeInTheDocument()
    expect(within(sheet).getByText('Turns 36 in 13 days')).toBeInTheDocument()
    expect(within(sheet).getByRole('link', { name: 'Call' })).toHaveAttribute(
      'href',
      'tel:+460701234567',
    )
    expect(within(sheet).getByRole('link', { name: 'Message' })).toHaveAttribute(
      'href',
      'sms:+460701234567',
    )
    expect(within(sheet).getByText('Loves tulips')).toBeInTheDocument()
  })

  it('adds a person with a birthday whose year is unknown', async () => {
    serve()
    show()
    fireEvent.click((await screen.findAllByRole('button', { name: 'Add person' }))[0])
    const form = await screen.findByRole('form', { name: 'Add person' })
    fireEvent.change(within(form).getByLabelText('Name'), { target: { value: 'Lena Berg' } })
    fireEvent.click(within(form).getByLabelText('Year unknown'))
    fireEvent.change(within(form).getByLabelText('Day'), { target: { value: '14' } })
    fireEvent.change(within(form).getByLabelText('Month'), { target: { value: '7' } })
    fireEvent.click(within(form).getByLabelText('Colleagues'))
    fireEvent.click(within(form).getByRole('button', { name: 'Add person' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toEqual({
      method: 'POST',
      url: '/api/people',
      body: { name: 'Lena Berg', birthday: '07-14', phone: '', circles: ['c-0003'], note: '' },
    })
  })

  it('checks the form before sending', async () => {
    serve()
    show()
    fireEvent.click((await screen.findAllByRole('button', { name: 'Add person' }))[0])
    const form = await screen.findByRole('form', { name: 'Add person' })
    fireEvent.change(within(form).getByLabelText('Phone'), { target: { value: 'call me' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Add person' }))
    expect(await within(form).findByText('Write a name')).toBeInTheDocument()
    expect(within(form).getByText('Only digits, spaces and + - ( )')).toBeInTheDocument()
    expect(calls).toHaveLength(0)
  })

  it('hides "New circle" once there are five', async () => {
    const five = [1, 2, 3, 4, 5].map((n) => ({ id: `c-000${n}`, name: `C${n}`, slot: n, count: 0 }))
    serve({ circles: five, people: [], events: [] })
    show()
    expect(await screen.findByRole('button', { name: 'C5, 0 people' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'New circle' })).toBeNull()
  })

  it('asks for a Pi update when the backend has no circles yet', async () => {
    serve(null)
    show()
    expect(await screen.findByText('Circles needs the latest Elsa on the Pi')).toBeInTheDocument()
  })
})

describe('events in Circles', () => {
  it('lists coming events first, then the ones without a date', async () => {
    serve()
    show()
    const tile = await screen.findByRole('region', {
      name: 'Appointments, meetings, trips and visits',
    })
    const rows = within(within(tile).getByRole('list', { name: 'Events' })).getAllByRole('button')
    expect(rows.map((r) => r.getAttribute('aria-label'))).toEqual([
      'Trip to Lahore, Sun 20 Dec 2026',
      'Visit, No date yet',
    ])
    expect(within(tile).getByText('With Sara Khan, Omar Farooq')).toBeInTheDocument()
    expect(within(tile).getByText('Bring gifts')).toBeInTheDocument()
  })

  it('adds an event from a person, with that person already joining', async () => {
    serve()
    show()
    fireEvent.click(await screen.findByRole('button', { name: /^Sara Khan/ }))
    const sheet = await screen.findByRole('dialog', { name: 'Sara Khan' })
    const theirs = within(sheet).getByRole('region', { name: 'Events with Sara Khan' })
    expect(within(theirs).getByText('With Omar Farooq')).toBeInTheDocument() // not "Sara"
    fireEvent.click(within(theirs).getByRole('button', { name: 'Add event' }))

    const form = await screen.findByRole('form', { name: 'Add event' })
    expect(within(form).getByRole('button', { name: 'Sara Khan' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    fireEvent.click(within(form).getByRole('button', { name: 'Appointment' }))
    fireEvent.change(within(form).getByLabelText('Title'), { target: { value: 'Dentist' } })
    fireEvent.change(within(form).getByLabelText('Date'), { target: { value: '2026-11-12' } })
    fireEvent.change(within(form).getByLabelText('Time'), { target: { value: '14:30' } })
    fireEvent.change(within(form).getByLabelText('Note'), { target: { value: 'Card | ID' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toEqual({
      method: 'POST',
      url: '/api/circles/events',
      body: {
        category: 'appointment',
        title: 'Dentist',
        date: '2026-11-12',
        time: '14:30',
        place: '',
        people: ['p-0002'],
        note: 'Card / ID',
      },
    })
    // back to Sara afterwards
    expect(await screen.findByRole('dialog', { name: 'Sara Khan' })).toBeInTheDocument()
  })

  it('needs one field, but any one will do', async () => {
    serve()
    show()
    const tile = await screen.findByRole('region', {
      name: 'Appointments, meetings, trips and visits',
    })
    fireEvent.click(within(tile).getByRole('button', { name: 'Add event' }))
    const form = await screen.findByRole('form', { name: 'Add event' })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    expect(await within(form).findByText('Fill in at least one field.')).toBeInTheDocument()
    expect(calls).toHaveLength(0)

    fireEvent.click(within(form).getByRole('button', { name: 'Visit' }))
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0].body).toEqual({
      category: 'visit',
      title: '',
      date: null,
      time: null,
      place: '',
      people: [],
      note: '',
    })
  })

  it('edits and deletes an event', async () => {
    serve()
    show()
    fireEvent.click(await screen.findByRole('button', { name: 'Trip to Lahore, Sun 20 Dec 2026' }))
    const form = await screen.findByRole('form', { name: 'Edit event' })
    expect(within(form).getByLabelText('Place')).toHaveValue('Lahore')
    expect(within(form).getByRole('button', { name: 'Travel' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    fireEvent.click(within(form).getByRole('button', { name: 'Omar Farooq' })) // Omar can't come
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toMatchObject({
      method: 'PUT',
      url: '/api/circles/events/v-0001',
      body: { title: 'Trip to Lahore', people: ['p-0002'], date: '2026-12-20' },
    })

    fireEvent.click(await screen.findByRole('button', { name: 'Trip to Lahore, Sun 20 Dec 2026' }))
    const again = await screen.findByRole('form', { name: 'Edit event' })
    fireEvent.click(within(again).getByRole('button', { name: 'Delete Trip to Lahore' }))
    fireEvent.click(within(again).getByRole('button', { name: 'Yes, delete' }))
    await waitFor(() => expect(calls).toHaveLength(2))
    expect(calls[1]).toMatchObject({ method: 'DELETE', url: '/api/circles/events/v-0001' })
  })
})
