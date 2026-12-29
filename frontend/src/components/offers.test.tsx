import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import CheaperOffers from './CheaperOffers'

const view = {
  send: ['Milk', 'Bananas'],
  more: 0,
  shops: ['Willys', 'ICA', 'Coop', 'Lidl', 'Hemköp'],
  city: 'Stockholm',
  last: null,
}
const found = {
  at: '2026-10-30T14:05:00+01:00',
  city: 'Stockholm',
  shops: view.shops,
  best_shop: 'Willys',
  note: 'From the shops’ offer pages.',
  answer: '',
  dropped: 1,
  sources: [{ title: 'Willys erbjudanden', url: 'https://www.willys.se/erbjudanden' }],
  items: [
    {
      name: 'Milk',
      qty: '2',
      usual: '15.00',
      usual_shop: 'ICA',
      below_usual: true,
      offers: [
        {
          shop: 'Willys',
          product: 'Garant mellanmjölk',
          price: '12.90',
          unit: '1.5 l',
          offer: true,
          offer_text: 'Extrapris',
          valid_until: '2026-11-01',
          source: 'https://www.willys.se/x',
          cheapest: true,
        },
      ],
    },
    { name: 'Bananas', qty: '1', usual: null, usual_shop: null, below_usual: false, offers: [] },
  ],
}

it('shows what would be sent, and searches only on the button', async () => {
  const sent: { url: string; method?: string }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      sent.push({ url, method: init?.method })
      const body = init?.method === 'POST' ? found : view
      return new Response(JSON.stringify(body), { status: 200 })
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <CheaperOffers currency="SEK" />
    </QueryClientProvider>,
  )
  expect(await screen.findByText(/Sends only Milk, Bananas/)).toBeVisible()
  expect(sent.some((s) => s.method === 'POST')).toBe(false)
  fireEvent.click(screen.getByRole('button', { name: 'Look for cheaper offers' }))
  expect(await screen.findByText('Willys', { selector: 'strong' })).toBeVisible()
  expect(screen.getByText(/Cheaper than you usually pay/)).toBeVisible()
  expect(screen.getByText(/Extrapris until 11-01/)).toBeVisible()
  expect(screen.getByText('No price found.')).toBeVisible()
  await waitFor(() => expect(screen.getByRole('button', { name: 'Search again' })).toBeVisible())
  vi.unstubAllGlobals()
})
