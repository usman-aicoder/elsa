import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { Routes } from '../../api/client'
import RouteView from './RouteView'

const routes: Routes = {
  id: 'r-1',
  start: 'Karlbergsvägen 3A',
  end: 'Kungsträdgården',
  asked: 'arriving by 09:00 on Sat 31 Oct',
  event: '',
  note: null,
  options: [
    {
      depart: '2099-10-31T08:41:00+01:00',
      arrive: '2099-10-31T08:56:00+01:00',
      minutes: 15,
      changes: 1,
      summary: '🚶 4 min · 🚇 17 · 🚇 10',
      leave_at: '2099-10-31T08:36:00+01:00',
      legs: [
        {
          mode: 'walk',
          line: '',
          direction: '',
          start: 'Karlbergsvägen 3A',
          end: 'Odenplan',
          depart: '2099-10-31T08:41:00+01:00',
          arrive: '2099-10-31T08:45:00+01:00',
          platform: '',
          minutes: 4,
        },
        {
          mode: 'metro',
          line: '17',
          direction: 'Skarpnäck',
          start: 'Odenplan',
          end: 'T-Centralen',
          depart: '2099-10-31T08:45:00+01:00',
          arrive: '2099-10-31T08:50:00+01:00',
          platform: '2',
          minutes: 5,
        },
      ],
    },
  ],
}

it('shows the ways, the steps of the one picked, and sets a reminder to leave', async () => {
  const sent: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (_url: string, init?: RequestInit) => {
      sent.push(JSON.parse(String(init?.body)))
      return new Response(JSON.stringify({ id: 'r-9' }), { status: 201 })
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <RouteView routes={routes} />
    </QueryClientProvider>,
  )
  expect(screen.getByText(/arriving by 09:00 on Sat 31 Oct/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /08:41 → 08:56/ }))
  expect(screen.getByText(/towards Skarpnäck from Odenplan \(platform 2\)/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: '⏰ Remind me at 08:36 to leave' }))
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Reminder set'))
  expect(sent[0]).toEqual({
    kind: 'once',
    date: '2099-10-31',
    time: '08:36',
    text: 'Leave for Kungsträdgården (🚶 4 min · 🚇 17 · 🚇 10, 08:41)',
  })
  vi.unstubAllGlobals()
})
