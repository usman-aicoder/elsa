import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import type { HealthOverview } from '../api/client'
import HealthPage from './HealthPage'

const days = Array.from({ length: 14 }, (_, i) => {
  const d = new Date(Date.UTC(2026, 9, 17 + i))
  return {
    day: d.toISOString().slice(0, 10),
    calories: i === 13 ? '1350' : i === 12 ? '1650' : '0',
    water: i === 13 ? '6' : '0',
    activity: '0',
    steps: '0',
    breaks: i === 13 ? '2' : '0',
  }
})

const overview: HealthOverview = {
  units: { weight: 'kg', sugar: 'mmol/L', calories: 'kcal', steps: 'steps', activity: 'min' },
  people: [
    {
      name: 'Alex',
      about: {
        height: '175',
        sex: 'male',
        born: 1986,
        level: 'light',
        note: 'lactose intolerant',
        bmi: '26.6',
        text: '175 cm · BMI 26.6 · lightly active',
        reminders: 'reminders: lunch 13:10 (learned), water every 2h',
      },
      goals: [
        { kind: 'calories', value: '1800', high: null, by: null, text: 'at most 1 800 kcal a day' },
        { kind: 'water', value: '8', high: null, by: null, text: 'at least 8 glasses a day' },
        { kind: 'sugar', value: '4', high: '7', by: null, text: '4–7 mmol/L' },
      ],
      today: [
        { kind: 'calories', total: '1350', goal: '1800', text: '1 350 of 1 800 kcal' },
        { kind: 'steps', total: '0', goal: null, text: '0 steps' },
        { kind: 'activity', total: '0', goal: null, text: '0 min' },
        { kind: 'water', total: '6', goal: '8', text: '6 of 8 glasses' },
      ],
      weight: '81.4',
      weight_at: '2026-10-30T08:00:00',
      weight_change_week: '-0.6',
      weight_series: [],
      sugar: '6.2',
      sugar_at: '2026-10-30T07:30:00',
      sugar_note: 'fasting',
      sugar_week: '1 of 2 readings in range this week',
      sugar_series: [],
      recent: [
        {
          id: 'h-cd34',
          at: '2026-10-30T13:10:00',
          person: 'Alex',
          kind: 'calories',
          value: '600',
          note: 'lunch: rice and dal',
        },
        {
          id: 'h-ab12',
          at: '2026-10-30T08:00:00',
          person: 'Alex',
          kind: 'weight',
          value: '81.4',
          note: '',
        },
      ],
      days,
      meals_week: [
        { meal: 'breakfast', kcal: '750', days: 2 },
        { meal: 'lunch', kcal: '2250', days: 2 },
      ],
      meals_today: ['lunch'],
      streak: 2,
    },
    {
      name: 'noor',
      about: { sex: '', level: '', note: '', text: '', reminders: '' },
      goals: [],
      today: [],
      weight_series: [],
      sugar_note: '',
      sugar_week: '',
      sugar_series: [],
      recent: [],
      days: [],
      meals_week: [],
      meals_today: [],
      streak: 0,
    },
  ],
}

function page() {
  const sent: { url: string; method?: string; body?: unknown }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      sent.push({ url, method: init?.method, body: init?.body && JSON.parse(String(init.body)) })
      if (url === '/api/wellness/readings') return new Response('{}', { status: 201 })
      return new Response(JSON.stringify(overview), { status: 200 })
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/health']}>
        <Routes>
          <Route path="/health/:person?" element={<HealthPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return sent
}

afterEach(() => vi.unstubAllGlobals())

it('first shows only the names, and a name opens that person’s report card', async () => {
  const sent = page()
  const alex = await screen.findByRole('link', { name: "Alex's report card" })
  expect(screen.getByRole('link', { name: "noor's report card" })).toBeInTheDocument()
  expect(screen.queryByText('1 350')).not.toBeInTheDocument() // only names on the first view

  fireEvent.click(alex)
  const hero = await screen.findByRole('region', { name: 'Alex' })
  expect(within(hero).getByText(/, Alex!/)).toBeInTheDocument()
  // calories under the ceiling counts, water 6 of 8 does not yet
  expect(within(hero).getByText('1 of 2 goals reached today. Keep going: small steps add up.'))

  const calories = screen.getByRole('group', { name: 'Calories today' })
  expect(within(calories).getByText('1 350')).toBeInTheDocument()
  expect(within(calories).getByText('450 left of 1 800 · Avg 1 500 kcal on logged days'))
  const streak = screen.getByRole('group', { name: 'Streak' })
  expect(within(streak).getByText('2')).toBeInTheDocument()
  expect(within(streak).getByText(/2 breaks today/)).toBeInTheDocument()

  const meals = screen.getByRole('list', { name: 'Logged today' })
  expect(within(meals).getByText('logged today')).toBeInTheDocument() // lunch
  expect(screen.getByText('2 250 kcal · 2 days')).toBeInTheDocument()

  const recent = screen.getByRole('region', { name: 'Recently logged' })
  expect(within(recent).getByText('Lunch')).toBeInTheDocument()
  expect(within(recent).getByText('Today 13:10')).toBeInTheDocument()

  const about = screen.getByRole('region', { name: 'About Alex' })
  expect(within(about).getByText('Keep in mind: lactose intolerant')).toBeInTheDocument()
  expect(within(about).getByText(/Reminders: lunch 13:10 \(learned\)/)).toBeInTheDocument()
  const weight = screen.getByRole('region', { name: 'Alex weight' })
  expect(within(weight).getByText('81.4 kg')).toBeInTheDocument()
  expect(screen.getByText('Blood sugar: 4–7 mmol/L')).toBeInTheDocument()

  const form = screen.getByRole('form', { name: 'Log for Alex' })
  fireEvent.change(within(form).getByLabelText('What'), { target: { value: 'sugar' } })
  fireEvent.change(within(form).getByLabelText('Value'), { target: { value: '5,8' } })
  fireEvent.change(within(form).getByLabelText('Note'), { target: { value: 'fasting' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Log' }))
  await waitFor(() =>
    expect(sent.find((s) => s.method === 'POST')?.body).toEqual({
      person: 'Alex',
      kind: 'sugar',
      value: '5.8',
      note: 'fasting',
    }),
  )

  fireEvent.click(screen.getByRole('link', { name: 'noor' }))
  expect(
    await screen.findByText('Nothing logged yet today. A glass of water is a good start 💧'),
  ).toBeInTheDocument()
})

it('the week chart switches between measures and has the numbers as a table', async () => {
  page()
  fireEvent.click(await screen.findByRole('link', { name: "Alex's report card" }))
  const week = await screen.findByRole('region', { name: 'Last 7 days' })
  expect(within(week).getByText('3 000 kcal in all · avg 1 500 on 2 days')).toBeInTheDocument()
  fireEvent.click(within(week).getByRole('button', { name: 'Water' }))
  expect(within(week).getByText('6 glasses in all · avg 6 on 1 day')).toBeInTheDocument()
  expect(within(week).getByRole('table')).toBeInTheDocument()
})
