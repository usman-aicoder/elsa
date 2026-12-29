import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import type { FoodIn, FoodOut } from '../api/client'
import CommandCard from '../components/chat/CommandCard'
import DinnerTile from '../components/DinnerTile'
import FoodSettings from '../components/FoodSettings'
import { dayCalories, shiftWeek, weekLabel } from '../food'
import { dashboard } from '../test/fixtures'
import FoodPage from './FoodPage'

const day = (
  date: string,
  b: string | null,
  l: string | null,
  d: string | null,
  kcal: number | null,
) => ({
  date,
  breakfast: b,
  lunch: l,
  dinner: d,
  calories: kcal,
  complete: true,
})

const DATA: FoodOut = {
  calories: 2000,
  foods: [
    {
      id: 'f-0001',
      name: 'Oatmeal with berries',
      meals: ['breakfast'],
      calories: 350,
      ingredients: ['Rolled oats, 1 dl', 'Milk, 2.5 dl'],
      steps: ['Bring the milk to a boil', 'Stir in the oats'],
    },
    {
      id: 'f-0002',
      name: 'Lentil soup',
      meals: ['lunch', 'dinner'],
      calories: 380,
      ingredients: [],
      steps: [],
    },
    {
      id: 'f-0003',
      name: 'Chicken biryani',
      meals: ['dinner'],
      calories: 650,
      ingredients: [],
      steps: [],
    },
    {
      id: 'f-0004',
      name: 'Friday tacos',
      meals: ['dinner'],
      calories: 620,
      ingredients: [],
      steps: [],
    },
  ],
  week: {
    start: '2026-10-26',
    planned: true,
    days: [
      day('2026-10-26', 'f-0001', 'f-0002', 'f-0003', 1380),
      day('2026-10-27', null, null, null, null),
      day('2026-10-28', null, null, null, null),
      day('2026-10-29', null, null, null, null),
      day('2026-10-30', 'f-0001', 'f-0002', 'f-0004', 1350),
      day('2026-10-31', null, null, null, null),
      day('2026-11-01', null, null, null, null),
    ],
  },
}

const LIBRARY: FoodIn[] = [
  { name: 'Oatmeal with berries', meals: ['breakfast'], calories: 350, ingredients: [], steps: [] },
  { name: 'Chicken wrap', meals: ['lunch'], calories: 520, ingredients: [], steps: [] },
  { name: 'Salmon with potatoes', meals: ['dinner'], calories: 600, ingredients: [], steps: [] },
]

const calls: { method: string; url: string; body?: unknown }[] = []

function serve(food: FoodOut | null = DATA) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      if (method !== 'GET') {
        const body = init?.body ? JSON.parse(String(init.body)) : undefined
        calls.push({ method, url, body })
        if (method === 'DELETE') return new Response(null, { status: 204 })
        return new Response(JSON.stringify(url.includes('/plan/') ? DATA.week.days[4] : DATA))
      }
      if (url === '/api/dashboard') return new Response(JSON.stringify(dashboard))
      if (url === '/api/food/library') return new Response(JSON.stringify(LIBRARY))
      if (url.startsWith('/api/food') && food) return new Response(JSON.stringify(food))
      return new Response(JSON.stringify({ detail: 'Not Found' }), { status: 404 })
    }),
  )
}

function show(children: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{children}</MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  calls.length = 0
})
afterEach(() => vi.unstubAllGlobals())

describe('food helpers', () => {
  it('writes weeks and calories', () => {
    expect(weekLabel('2026-10-26')).toBe('26 Oct – 1 Nov')
    expect(weekLabel('2026-11-02')).toBe('2–8 Nov')
    expect(shiftWeek('2026-10-26', 1)).toBe('2026-11-02')
    expect(dayCalories(DATA.week.days[0], 2000)).toBe('1,380 of 2,000 kcal')
    expect(dayCalories({ ...DATA.week.days[0], complete: false }, null)).toBe(
      '1,380 kcal planned · a dish has no calories yet',
    )
  })
})

describe('Food page', () => {
  it('shows the week and opens a meal with its calories and recipe', async () => {
    serve()
    show(<FoodPage />)
    const week = await screen.findByRole('list', { name: 'Week plan' })
    const friday = within(week).getByRole('listitem', { name: 'Friday 30 October' })
    expect(friday).toHaveAttribute('aria-current', 'date')
    expect(within(friday).getByText('1,350 of 2,000 kcal')).toBeInTheDocument()
    expect(screen.getByText('Today: 1,350 of 2,000 kcal')).toBeInTheDocument()

    fireEvent.click(within(friday).getByRole('button', { name: 'Breakfast: Oatmeal with berries' }))
    const sheet = await screen.findByRole('dialog', { name: 'Oatmeal with berries' })
    expect(within(sheet).getByText(/about 350 kcal/)).toBeInTheDocument()
    expect(within(sheet).getByText('Rolled oats, 1 dl')).toBeInTheDocument()
    expect(within(sheet).getByText('Stir in the oats')).toBeInTheDocument()

    fireEvent.click(within(sheet).getByRole('button', { name: 'Something else' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toEqual({
      method: 'PUT',
      url: '/api/food/plan/2026-10-30/breakfast',
      body: { swap: true },
    })
  })

  it('chooses another food for a meal', async () => {
    serve()
    show(<FoodPage />)
    const week = await screen.findByRole('list', { name: 'Week plan' })
    const friday = within(week).getByRole('listitem', { name: 'Friday 30 October' })
    fireEvent.click(within(friday).getByRole('button', { name: 'Dinner: Friday tacos' }))
    const sheet = await screen.findByRole('dialog', { name: 'Friday tacos' })
    expect(
      within(sheet).getByText('No recipe yet. Edit it to add the ingredients and steps.'),
    ).toBeInTheDocument()
    fireEvent.click(within(sheet).getByRole('button', { name: 'Change food' }))
    const choose = await screen.findByRole('dialog', { name: 'Change dinner' })
    expect(within(choose).queryByRole('button', { name: /Oatmeal/ })).toBeNull() // breakfast only
    fireEvent.click(within(choose).getByRole('button', { name: /Chicken biryani/ }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toEqual({
      method: 'PUT',
      url: '/api/food/plan/2026-10-30/dinner',
      body: { food: 'f-0003' },
    })
  })

  it('a typed food or a common food goes into the meal', async () => {
    serve()
    show(<FoodPage />)
    const week = await screen.findByRole('list', { name: 'Week plan' })
    const friday = within(week).getByRole('listitem', { name: 'Friday 30 October' })
    fireEvent.click(within(friday).getByRole('button', { name: 'Lunch: Lentil soup' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Change food' }))
    const choose = await screen.findByRole('dialog', { name: 'Change lunch' })
    fireEvent.change(within(choose).getByLabelText('Any other food'), {
      target: { value: 'Fish and fries' },
    })
    fireEvent.click(within(choose).getByRole('button', { name: 'Use it' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toEqual({
      method: 'PUT',
      url: '/api/food/plan/2026-10-30/lunch',
      body: { name: 'Fish and fries' },
    })

    fireEvent.click(await screen.findByRole('button', { name: 'Change food' }))
    const again = await screen.findByRole('dialog', { name: 'Change lunch' })
    const common = within(again).getByRole('region', { name: 'Common foods' })
    fireEvent.click(within(common).getByRole('button', { name: /Chicken wrap/ }))
    await waitFor(() => expect(calls).toHaveLength(2))
    expect(calls[1].body).toEqual({ name: 'Chicken wrap' })
  })

  it('plans the week again', async () => {
    serve()
    show(<FoodPage />)
    fireEvent.click(await screen.findByRole('button', { name: 'Plan again' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toEqual({
      method: 'POST',
      url: '/api/food/plan',
      body: { week: '2026-10-26' },
    })
  })

  it('points to Settings when there are no foods, and asks for a Pi update on an old Pi', async () => {
    serve({ ...DATA, foods: [] })
    const { unmount } = show(<FoodPage />)
    expect(await screen.findByRole('link', { name: 'Pick the foods you eat' })).toHaveAttribute(
      'href',
      '/settings#food',
    )
    unmount()
    serve(null)
    show(<FoodPage />)
    expect(await screen.findByText('Food needs the latest Elsa on the Pi')).toBeInTheDocument()
  })
})

describe('Settings → Food', () => {
  it('sets the daily calories, adds common foods and removes one', async () => {
    serve()
    show(<FoodSettings />)
    const calories = await screen.findByRole('spinbutton', { name: /Calories per day/ })
    expect(calories).toHaveValue(2000)
    fireEvent.change(calories, { target: { value: '1800' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toEqual({ method: 'PUT', url: '/api/food/diet', body: { calories: 1800 } })

    // starter foods already in my list are not offered again
    expect(await screen.findByRole('button', { name: 'Add Chicken wrap' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Add Oatmeal with berries' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Add Chicken wrap' }))
    await waitFor(() => expect(calls).toHaveLength(2))
    expect(calls[1]).toEqual({
      method: 'POST',
      url: '/api/food/setup',
      body: { foods: [{ name: 'Chicken wrap' }] },
    })

    fireEvent.click(screen.getByRole('button', { name: 'Delete Friday tacos' }))
    fireEvent.click(await screen.findByRole('button', { name: /Yes, delete/ }))
    await waitFor(() => expect(calls).toHaveLength(3))
    expect(calls[2]).toEqual({ method: 'DELETE', url: '/api/foods/f-0004', body: undefined })
  })

  it('refuses a target out of range without sending it', async () => {
    serve()
    show(<FoodSettings />)
    const calories = await screen.findByRole('spinbutton', { name: /Calories per day/ })
    fireEvent.change(calories, { target: { value: '400' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText(/from 1000 to 5000/)).toBeInTheDocument()
    expect(calls).toHaveLength(0)
  })
})

describe('Food today and chat', () => {
  it('the home tile shows today’s three meals and calories', async () => {
    serve()
    show(<DinnerTile dinner={null} today="2026-10-30" />)
    const tile = await screen.findByRole('region', { name: 'Food today' })
    expect(within(tile).getByText('Oatmeal with berries')).toBeInTheDocument()
    expect(within(tile).getByText('Lentil soup')).toBeInTheDocument()
    expect(within(tile).getByText('Friday tacos')).toBeInTheDocument()
    expect(within(tile).getByText('1,350 of 2,000 kcal')).toBeInTheDocument()
  })

  it('a chat card for a meal saves the edited food', async () => {
    serve()
    const onConfirm = vi.fn().mockResolvedValue({})
    show(
      <CommandCard
        card={{
          type: 'card',
          tool: 'plan_meal',
          question: 'Monday 2 Nov, dinner: Pasta?',
          confidence: null,
          warnings: ['“Pasta” is not in your foods yet; it will be added for dinner.'],
          meal: { date: '2026-11-02', meal: 'dinner', food: 'Pasta' },
        }}
        today="2026-10-30"
        currency="SEK"
        categories={[]}
        onConfirm={onConfirm}
        onCancel={() => {}}
      />,
    )
    expect(screen.getByText(/not in your foods yet/)).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Food'), { target: { value: 'Pasta carbonara' } })
    fireEvent.change(screen.getByLabelText('Meal'), { target: { value: 'lunch' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(onConfirm).toHaveBeenCalledWith({
        tool: 'plan_meal',
        meal: { date: '2026-11-02', meal: 'lunch', food: 'Pasta carbonara' },
      }),
    )
  })
})
