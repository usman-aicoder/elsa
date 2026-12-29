import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import ChatPanel from './ChatPanel'

const trace = {
  guard: null,
  needle_calls: [],
  confidence: null,
  reasoning: null,
  ungrounded: [],
  negation: false,
  policy: { refuse_below: 0.1, read_auto_at: 0.4, note_auto_at: 0.7 },
  decisions: [],
  fixes: [],
}
const topics = [
  { key: 'calendar', icon: '📅', name: 'Calendar', what: 'Your events and plans.' },
  { key: 'expenses', icon: '💸', name: 'Expenses', what: 'What you spend.' },
].map((t) => ({ ...t, say: [], tips: [], tries: [], page: '' }))
const expenses = {
  ...topics[1],
  say: ['Spent 240 on groceries'],
  tips: ['On the Expenses page: Log expense.'],
  tries: ['how much did I spend this month?'],
  page: '/expenses',
}
const guide = (text: string) =>
  text === 'expenses'
    ? { greeting: '💸 Expenses', topic: expenses, topics }
    : { greeting: "Hi Alex 👋 I'm Elsa, here to help with your daily life.", topics }

describe('the guide in the Ask bubble', () => {
  const sent: string[] = []
  beforeEach(() => {
    sent.length = 0
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url !== '/api/command') return new Response('{}', { status: 404 })
        const text = JSON.parse(String(init?.body)).text as string
        sent.push(text)
        const item = text.startsWith('how much')
          ? { type: 'result', tool: 'expense_summary', title: 'Spent this month', message: 'ok' }
          : { type: 'result', tool: 'guide', title: 'Guide', guide: guide(text) }
        return new Response(
          JSON.stringify({
            id: `c-${sent.length}`,
            text,
            confidence: null,
            latency_ms: 1,
            items: [item],
            trace,
          }),
        )
      }),
    )
  })
  afterEach(() => vi.unstubAllGlobals())

  it('“What can you do?” shows the topics; a topic opens its guide; its buttons ask or fill', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <ChatPanel />
        </MemoryRouter>
      </QueryClientProvider>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'What can you do?' }))
    expect(await screen.findByText(/here to help with your daily life/)).toBeInTheDocument()
    const list = screen.getByRole('list', { name: 'Topics' })
    fireEvent.click(within(list).getByRole('button', { name: /Expenses/ }))
    const shown = await screen.findByRole('group', { name: 'Expenses guide' })
    expect(sent).toEqual(['What can you do?', 'expenses'])
    expect(within(shown).getByText('On the Expenses page: Log expense.')).toBeInTheDocument()
    expect(within(shown).getByRole('link', { name: /Open Expenses/ })).toHaveAttribute(
      'href',
      '/expenses',
    )

    fireEvent.click(within(shown).getByRole('button', { name: '“Spent 240 on groceries”' }))
    expect(screen.getByLabelText('Command')).toHaveValue('Spent 240 on groceries')
    expect(sent).toHaveLength(2) // an example is put in the box, not sent

    fireEvent.click(within(shown).getByRole('button', { name: 'How much did I spend this month?' }))
    expect(await screen.findByText('Spent this month')).toBeInTheDocument()
    expect(sent[2]).toBe('how much did I spend this month?')
    expect(screen.getByLabelText('Command')).toHaveValue('Spent 240 on groceries') // kept
  })
})
