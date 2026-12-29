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
  source: 'frontier',
}
const draft = {
  id: 'fp-1',
  person: 'Alex',
  meal: 'dinner',
  source: 'words',
  items: [
    { name: 'Chicken soup', portion: '1 bowl', kcal: 250 },
    { name: 'Bread', portion: '2 slices', kcal: 160 },
  ],
  kcal: 410,
  protein_g: null,
  carbs_g: null,
  fat_g: null,
  note: 'Butter on the bread is a guess.',
}

describe('model first in the Ask box', () => {
  const posted: { url: string; body: unknown }[] = []
  beforeEach(() => {
    posted.length = 0
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        const body = init?.body ? JSON.parse(String(init.body)) : null
        posted.push({ url, body })
        if (url.endsWith('/rating')) return new Response(null, { status: 204 })
        if (url.endsWith('/save'))
          return new Response(JSON.stringify({ id: 'h-1', value: '410' }), { status: 201 })
        if (url !== '/api/command') return new Response('{}', { status: 404 })
        const calories = (body.text as string).startsWith('Calories')
        const item = calories
          ? {
              type: 'result',
              tool: 'estimate_meal',
              title: 'Dinner for Alex: about 410 kcal',
              food: draft,
            }
          : { type: 'result', tool: 'expense_summary', title: 'Spent this week', message: 'ok' }
        return new Response(
          JSON.stringify({
            id: calories ? 'c-1' : 'c-2',
            text: body.text,
            confidence: 0.65,
            latency_ms: 900,
            items: [item],
            trace,
            rate: !calories,
            note: calories
              ? null
              : "The frontier model can't be reached. Elsa's own rules answered instead.",
          }),
        )
      }),
    )
  })
  afterEach(() => vi.unstubAllGlobals())

  function show() {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <ChatPanel />
        </MemoryRouter>
      </QueryClientProvider>,
    )
  }

  function say(text: string) {
    fireEvent.change(screen.getByLabelText('Command'), { target: { value: text } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  }

  it('a meal’s calories come as an estimate to correct, logged only on Log', async () => {
    show()
    say('Calories for today dinner. Chicken soup and two breads')
    const card = await screen.findByRole('group', { name: 'Calorie estimate for Alex' })
    expect(screen.getByText('Dinner for Alex: about 410 kcal')).toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Rate this answer' })).not.toBeInTheDocument()
    fireEvent.change(within(card).getByLabelText('kcal 2'), { target: { value: '200' } })
    fireEvent.click(within(card).getByRole('button', { name: 'Log 450 kcal' }))
    expect(await screen.findByText('✓ Logged 450 kcal (dinner) for Alex.')).toBeInTheDocument()
    const saved = posted.find((p) => p.url.endsWith('/save'))!
    expect(saved.url).toBe('/api/wellness/food-photo/fp-1/save')
    expect(saved.body).toEqual({
      person: 'Alex',
      meal: 'dinner',
      items: [
        { name: 'Chicken soup', portion: '1 bowl', kcal: 250 },
        { name: 'Bread', portion: '2 slices', kcal: 200 },
      ],
    })
  })

  it('a new question asks for a rating, and says when Elsa’s rules answered', async () => {
    show()
    say('what did I spend this week')
    const rate = await screen.findByRole('group', { name: 'Rate this answer' })
    expect(screen.getByText(/own rules answered instead/)).toBeInTheDocument()
    fireEvent.click(within(rate).getByRole('button', { name: 'Wrong answer' }))
    expect(await screen.findByText('Thanks, noted for teaching Elsa.')).toBeInTheDocument()
    const rating = posted.find((p) => p.url.endsWith('/rating'))!
    expect(rating).toEqual({ url: '/api/command/c-2/rating', body: { good: false } })
  })
})
