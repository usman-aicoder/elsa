import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import FoodPhoto from './FoodPhoto'
import FrontierWeekPlan from './FrontierWeekPlan'

const frontier = {
  provider: 'anthropic',
  model: 'claude-haiku-5-5',
  key_set: true,
  key_last4: '1234',
  commands: false,
  answers: false,
  receipts: false,
  food_photos: true,
  food_plan: true,
  providers: [],
}

type Sent = { url: string; method?: string; body?: unknown }

function serve(routes: Record<string, unknown>): Sent[] {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      let body: unknown
      if (typeof init?.body === 'string') body = JSON.parse(init.body)
      sent.push({ url, method: init?.method, body })
      const key = Object.keys(routes).find((k) => url.startsWith(k))
      return new Response(JSON.stringify(key ? routes[key] : {}), { status: 200 })
    }),
  )
  return sent
}

function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}

afterEach(() => vi.unstubAllGlobals())

it('a food photo becomes an estimate that can be corrected before it is logged', async () => {
  const sent = serve({
    '/api/settings/frontier': frontier,
    '/api/wellness/food-photo/fp-1/save': { id: 'h-1' },
    '/api/wellness/food-photo': {
      id: 'fp-1',
      person: 'Alex',
      meal: 'lunch',
      kcal: 700,
      items: [
        { name: 'Chicken biryani', portion: '1 plate', kcal: 620 },
        { name: 'Raita', portion: '1 bowl', kcal: 80 },
      ],
      note: 'Oil is hard to see.',
    },
  })
  wrap(<FoodPhoto person="Alex" />)
  const input = await screen.findByLabelText('Food photo for Alex', { selector: 'input' })
  fireEvent.change(input, {
    target: { files: [new File(['x'], 'plate.jpg', { type: 'image/jpeg' })] },
  })
  expect(await screen.findByText('About 700 kcal: check and correct, then log it')).toBeVisible()
  fireEvent.change(screen.getByLabelText('kcal 1'), { target: { value: '400' } })
  fireEvent.click(screen.getByRole('button', { name: 'Log 480 kcal' }))
  await waitFor(() =>
    expect(sent.find((s) => s.url.endsWith('/save'))?.body).toEqual({
      person: 'Alex',
      meal: 'lunch',
      items: [
        { name: 'Chicken biryani', portion: '1 plate', kcal: 400 },
        { name: 'Raita', portion: '1 bowl', kcal: 80 },
      ],
    }),
  )
})

it('the week from the frontier model is shown first and used only on "Use this plan"', async () => {
  const sent = serve({
    '/api/settings/frontier': frontier,
    '/api/food/plan/frontier/wp-1/accept': { foods: [], week: { days: [] } },
    '/api/food/plan/frontier': {
      id: 'wp-1',
      week: '2026-11-02',
      days: [{ date: '2026-11-02', breakfast: null, lunch: 'Dal tadka', dinner: 'Lentil soup' }],
      new_foods: [
        { name: 'Dal tadka', meals: ['lunch'], calories: 420, ingredients: [], steps: [] },
      ],
      note: 'More lentils this week.',
      dropped: ['Pork schnitzel (has pork)'],
    },
  })
  wrap(<FrontierWeekPlan week="2026-11-02" />)
  fireEvent.click(await screen.findByRole('button', { name: 'Plan with the frontier model' }))
  expect(await screen.findByText('More lentils this week.')).toBeVisible()
  expect(screen.getByText('new')).toBeVisible()
  expect(screen.getByText('Left out: Pork schnitzel (has pork)')).toBeVisible()
  expect(sent.some((s) => s.url.includes('/accept'))).toBe(false)
  fireEvent.click(screen.getByRole('button', { name: 'Use this plan' }))
  await waitFor(() => expect(sent.some((s) => s.url.endsWith('/wp-1/accept'))).toBe(true))
})
