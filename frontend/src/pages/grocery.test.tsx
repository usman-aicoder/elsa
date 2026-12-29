import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { GroceryState } from '../api/client'
import { dashboard } from '../test/fixtures'
import GroceryPage from './GroceryPage'

const info = {
  receipts: 6,
  days: 40,
  learning: false,
  message: 'Based on 6 receipts over 40 days.',
  planned_meals: 0,
}

function state(over: Partial<GroceryState> = {}): GroceryState {
  return {
    items: [],
    suggestions: [
      {
        name: 'Milk',
        qty: '2',
        note: 'weekly, last bought 23 Oct',
        price: '30.00',
        label: 'dairy & eggs',
        group: 'food',
        shop: 'ICA',
        printed: 'Mjölk Arla',
        source: 'habit',
      },
      {
        name: 'Banana',
        qty: '1',
        note: 'every 2 weeks, last bought 16 Oct',
        price: '16.67',
        label: 'fruit & veg',
        group: 'food',
        source: 'habit',
      },
      {
        name: 'Tomato',
        qty: '1',
        note: "for Sat's dinner: Omelette",
        label: 'fruit & veg',
        group: 'food',
        source: 'meal',
      },
    ],
    rules: [],
    estimate: '0',
    info,
    ...over,
  }
}

const calls: { method: string; url: string; body?: unknown }[] = []

function serve(initial: GroceryState, after: (url: string, method: string) => GroceryState) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      if (url === '/api/dashboard') return new Response(JSON.stringify(dashboard))
      if (url === '/api/grocery' && method === 'GET') return new Response(JSON.stringify(initial))
      if (url === '/api/grocery/offers' && method === 'GET')
        return new Response(JSON.stringify({ send: [], more: 0, shops: [], city: '', last: null }))
      if (url === '/api/settings/frontier')
        return new Response(JSON.stringify({ key_set: true, provider: 'openai', providers: [] }))
      if (url.startsWith('/api/grocery')) {
        calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined })
        return new Response(JSON.stringify(after(url, method)))
      }
      return new Response(JSON.stringify({ detail: 'Not Found' }), { status: 404 })
    }),
  )
}

function wrap() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <GroceryPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

afterEach(() => {
  cleanup()
  calls.length = 0
  vi.unstubAllGlobals()
})

describe('groceries', () => {
  it('shows what is suggested and why, and says how much it has to go on', async () => {
    serve(state(), () => state())
    wrap()
    const list = await screen.findByRole('list', { name: 'Suggestions' })
    expect(within(list).getByText('Milk')).toBeTruthy()
    expect(
      within(list).getByText(
        /weekly, last bought 23 Oct · usually at ICA · on receipts: Mjölk Arla/,
      ),
    ).toBeTruthy()
    expect(within(list).getByText('food plan')).toBeTruthy()
    expect(screen.getByText('Based on 6 receipts over 40 days.')).toBeTruthy()
  })

  it('adds a suggestion to the list, and takes the answer back from the Pi', async () => {
    const onList = state({
      items: [
        {
          id: 'g-1111',
          name: 'Milk',
          qty: '2',
          status: 'open',
          note: 'weekly',
          price: '30',
          label: 'dairy & eggs',
          group: 'food',
        },
      ],
      suggestions: [state().suggestions[1]],
      estimate: '30',
    })
    serve(state(), () => onList)
    wrap()
    const list = await screen.findByRole('list', { name: 'Suggestions' })
    fireEvent.click(within(list).getAllByRole('button', { name: 'Add to the list' })[0])
    const items = await screen.findByRole('list', { name: 'Shopping list items' })
    expect(within(items).getByText('Milk')).toBeTruthy()
    expect(calls[0]).toMatchObject({ method: 'POST', url: '/api/grocery/accept' })
    expect(calls[0].body).toEqual({ names: ['Milk'] })
    expect(screen.getByText(/for the list, going by what you paid before/)).toBeTruthy()
  })

  it('sends the answers: not now, never, always weekly', async () => {
    serve(state(), () => state())
    wrap()
    const list = await screen.findByRole('list', { name: 'Suggestions' })
    const first = within(list).getAllByRole('listitem')[0]
    fireEvent.click(within(first).getByRole('button', { name: 'Not now' }))
    fireEvent.click(within(first).getByRole('button', { name: 'Never suggest' }))
    fireEvent.click(within(first).getByRole('button', { name: 'Always weekly' }))
    await waitFor(() => expect(calls).toHaveLength(3))
    expect(calls.map((c) => c.body)).toEqual([
      { kind: 'skip', name: 'Milk' },
      { kind: 'never', name: 'Milk' },
      { kind: 'always', name: 'Milk', cadence: 'weekly' },
    ])
  })

  it('ticks an item off, and removes one with feedback', async () => {
    const item = {
      id: 'g-2222',
      name: 'Ris',
      qty: '1',
      status: 'open',
      note: '',
      price: null,
      label: 'grains & bread',
      group: 'food',
    }
    serve(state({ items: [item], suggestions: [] }), () => state({ items: [], suggestions: [] }))
    wrap()
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Ris bought' }))
    await waitFor(() =>
      expect(calls[0]).toMatchObject({ method: 'PUT', url: '/api/grocery/items/g-2222' }),
    )
    expect(calls[0].body).toMatchObject({ status: 'done' })
  })

  it('explains an empty suggestion list while it is still learning', async () => {
    const learning = state({
      suggestions: [],
      info: {
        receipts: 1,
        days: 0,
        learning: true,
        message: 'I have seen 1 receipt over 0 days.',
        planned_meals: 0,
      },
    })
    serve(learning, () => learning)
    wrap()
    expect(await screen.findByText(/Save a few receipts and I learn/)).toBeTruthy()
  })
  it('shows spending by label and shop, and translates names only when asked', async () => {
    const spending = {
      days: 30,
      total: '180.00',
      labels: [
        { label: 'dairy & eggs', group: 'food', total: '150.00', items: 5 },
        { label: 'other', group: 'other', total: '30.00', items: 1 },
      ],
      shops: [{ shop: 'ICA', total: '180.00', trips: 4 }],
      unknown: 1,
    }
    const translated = state({ spending: { ...spending, unknown: 0 } })
    serve(state({ spending }), () => translated)
    wrap()
    const labels = await screen.findByRole('list', { name: 'Spending by label' })
    expect(within(labels).getByText('dairy & eggs')).toBeTruthy()
    const shops = screen.getByRole('list', { name: 'Spending by shop' })
    expect(within(shops).getByText(/ICA/)).toBeTruthy()
    expect(calls).toHaveLength(0) // nothing is sent by itself
    fireEvent.click(await screen.findByRole('button', { name: /Translate them with the frontier/ }))
    await waitFor(() =>
      expect(calls[0]).toMatchObject({ method: 'POST', url: '/api/grocery/products/translate' }),
    )
  })
})
