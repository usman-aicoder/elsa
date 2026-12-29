import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { resetStreams } from '../../api/streams'
import { setAskOpen } from '../../ask'
import SettingsPage from '../../pages/SettingsPage'
import DinnerTile from '../DinnerTile'
import AskWidget from './AskWidget'
import NewsTile from '../NewsTile'
import { dashboard } from '../../test/fixtures'

function wrap(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{node}</MemoryRouter>
    </QueryClientProvider>,
  )
}

/** A text stream the test feeds piece by piece. */
function controlledStream() {
  let controller!: ReadableStreamDefaultController<Uint8Array>
  const body = new ReadableStream<Uint8Array>({ start: (c) => (controller = c) })
  const enc = new TextEncoder()
  return {
    response: new Response(body, { status: 200, headers: { 'Content-Type': 'text/plain' } }),
    push: (text: string) => controller.enqueue(enc.encode(text)),
    end: () => controller.close(),
  }
}

type Handler = (url: string, init?: RequestInit) => Response | Promise<Response>
const calls: { url: string; body?: unknown; method?: string }[] = []

function serve(handler: Handler, wish: unknown = null, guide: unknown = null) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      // The chat first asks the Pi whether a sentence is a greeting or a topic, then whether it
      // changes the food plan; here it is neither.
      if (url === '/api/command/guide') return json(guide)
      if (url === '/api/food/wish') return json(wish)
      calls.push({
        url,
        method: init?.method,
        body: init?.body ? JSON.parse(String(init.body)) : undefined,
      })
      return handler(url, init)
    }),
  )
}

const json = (data: unknown, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(data), { status })

beforeEach(() => {
  calls.length = 0
  resetStreams()
  localStorage.clear()
  act(() => {
    setAskOpen(true) // also clears the red dot
    setAskOpen(false)
  })
})

function openAsk() {
  wrap(<AskWidget />)
  fireEvent.click(screen.getByRole('button', { name: 'Ask Elsa' }))
  return screen.getByRole('dialog', { name: 'Ask Elsa' })
}

/** Ask a question about my data and let the answer finish. */
async function askAndFinish(question: string, answer: string) {
  const stream = controlledStream()
  serve(() => stream.response)
  fireEvent.change(screen.getByLabelText('Question'), { target: { value: question } })
  fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
  await act(async () => {
    stream.push(answer)
    stream.end()
  })
  await screen.findByText(answer)
}
afterEach(() => vi.unstubAllGlobals())

describe('Ask Elsa chat', () => {
  it('“What can you do?” shows the guide from the Pi, not an answer from Qwen', async () => {
    const topics = [{ key: 'expenses', icon: '💸', name: 'Expenses', what: 'What you spend.' }].map(
      (t) => ({ ...t, say: [], tips: [], tries: [], page: '' }),
    )
    serve(() => json({}, 404), null, { greeting: "Hi 👋 I'm Elsa.", topics })
    const chat = openAsk()
    fireEvent.click(within(chat).getByRole('button', { name: 'What can you do?' }))
    fireEvent.click(within(chat).getByRole('button', { name: 'Ask' }))
    expect(await within(chat).findByText("Hi 👋 I'm Elsa.")).toBeInTheDocument()
    expect(within(chat).getByRole('button', { name: /Expenses/ })).toBeInTheDocument()
    expect(calls.map((c) => c.url)).not.toContain('/api/chat')
  })

  it('shows the answer while it is still being written', async () => {
    const stream = controlledStream()
    serve(() => stream.response)
    openAsk()
    fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'How much?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('Elsa is thinking…')).toBeInTheDocument()
    await act(async () => stream.push('You spent '))
    expect(await screen.findByText(/^You spent/)).toBeInTheDocument()
    await act(async () => {
      stream.push('2544.80 SEK.')
      stream.end()
    })
    expect(await screen.findByText('You spent 2544.80 SEK.')).toBeInTheDocument()
    expect(calls[0]).toEqual({ url: '/api/chat', method: 'POST', body: { question: 'How much?' } })
  })

  it('keeps answering after the chat is closed and shows a red dot when it is ready', async () => {
    const stream = controlledStream()
    serve(() => stream.response)
    openAsk()
    fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'How much?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText(/You can close the chat/)).toBeInTheDocument()
    fireEvent.click(screen.getAllByRole('button', { name: 'Close chat' })[0])
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ask Elsa' })).toBeInTheDocument() // no dot yet

    await act(async () => {
      stream.push('You spent 2086.00 SEK.')
      stream.end()
    })
    const bubble = await screen.findByRole('button', { name: 'Ask Elsa, new answer' })
    fireEvent.click(bubble)
    expect(await screen.findByText('You spent 2086.00 SEK.')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Close chat' }).length).toBeGreaterThan(0)
    expect(screen.queryByRole('button', { name: 'Ask Elsa, new answer' })).toBeNull()
    expect(calls.filter((c) => c.url === '/api/chat')).toHaveLength(1) // not asked twice
  })

  it('says clearly when Qwen is down', async () => {
    serve(() => json({ detail: 'Qwen is not available: Ollama is not running.' }, 503))
    openAsk()
    fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'Hi?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Qwen is not available: Ollama is not running.',
    )
  })

  it('web mode shows the answer with its source links', async () => {
    serve(() =>
      json({
        query: 'opening hours',
        answer: 'Open 10-19.',
        sources: [{ title: 'Systembolaget', url: 'https://www.systembolaget.se/x' }],
      }),
    )
    openAsk()
    fireEvent.click(screen.getByLabelText('Web'))
    expect(screen.getByText('Sent to Perplexity, outside your home network.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Web search'), { target: { value: 'opening hours' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(await screen.findByText('Open 10-19.')).toBeInTheDocument()
    const link = screen.getByRole('link', { name: 'Systembolaget' })
    expect(link).toHaveAttribute('href', 'https://www.systembolaget.se/x')
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    expect(calls[0]).toMatchObject({ url: '/api/search', body: { query: 'opening hours' } })
  })

  it('web search errors are shown, not thrown', async () => {
    serve(() => json({ detail: 'Add a Perplexity key on the Settings page.' }, 400))
    openAsk()
    fireEvent.click(screen.getByLabelText('Web'))
    fireEvent.change(screen.getByLabelText('Web search'), { target: { value: 'x' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Add a Perplexity key')
  })
})

describe('Ask Elsa chat, food', () => {
  it('a sentence that changes the food plan becomes a card instead of a Qwen answer', async () => {
    serve(() => json({ date: '2026-10-30', breakfast: null, lunch: 'f-0009', dinner: null }), {
      date: '2026-10-30',
      meal: 'lunch',
      food: 'Fish and fries',
      new: true,
    })
    openAsk()
    fireEvent.change(screen.getByLabelText('Question'), {
      target: { value: 'for today lunch add fish and fries' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('Change lunch on Friday 30 Oct?')).toBeInTheDocument()
    expect(screen.getByText(/not in your foods yet/)).toBeInTheDocument()
    expect(calls.some((c) => c.url === '/api/chat')).toBe(false) // Qwen is not asked
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(
      await screen.findByText('Done: Friday 30 Oct, lunch is Fish and fries.'),
    ).toBeInTheDocument()
    expect(calls.find((c) => c.method === 'PUT')).toEqual({
      url: '/api/food/plan/2026-10-30/lunch',
      method: 'PUT',
      body: { name: 'Fish and fries' },
    })
  })
})

describe('Ask Elsa chat, remembered', () => {
  it('floats as a button and opens as a chat panel', () => {
    wrap(<AskWidget />)
    const bubble = screen.getByRole('button', { name: 'Ask Elsa' })
    expect(bubble).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('dialog', { name: 'Ask Elsa' })).toBeNull()
    fireEvent.click(bubble)
    expect(screen.getByRole('dialog', { name: 'Ask Elsa' })).toBeInTheDocument()
    fireEvent.click(screen.getAllByRole('button', { name: 'Close chat' })[0])
    expect(screen.queryByRole('dialog', { name: 'Ask Elsa' })).toBeNull()
  })

  it('shows the last five exchanges again next time, until the chat is cleared', async () => {
    const first = openAsk()
    for (const n of [1, 2, 3, 4, 5, 6]) await askAndFinish(`Question ${n}?`, `Answer ${n}.`)
    expect(within(first).getAllByRole('listitem')).toHaveLength(5)
    cleanup()
    resetStreams()
    calls.length = 0
    act(() => setAskOpen(false))

    const again = openAsk() // a fresh start, e.g. after reloading the page
    const items = within(again).getAllByRole('listitem')
    expect(items).toHaveLength(5)
    expect(items[0]).toHaveTextContent('Question 2?Answer 2.')
    expect(items[4]).toHaveTextContent('Question 6?Answer 6.')
    expect(calls).toHaveLength(0) // nothing is asked again

    fireEvent.click(within(again).getByRole('button', { name: 'Clear chat' }))
    expect(within(again).queryAllByRole('listitem')).toHaveLength(0)
    expect(localStorage.getItem('elsa-ask')).toBeNull()
  })

  it('keeps web answers with their sources', async () => {
    serve(() => json({ query: 'q', answer: 'Open 10-19.', sources: [] }))
    openAsk()
    fireEvent.click(screen.getByLabelText('Web'))
    fireEvent.change(screen.getByLabelText('Web search'), { target: { value: 'hours' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    await screen.findByText('Open 10-19.')
    await waitFor(() => expect(localStorage.getItem('elsa-ask')).not.toBeNull())
    expect(JSON.parse(localStorage.getItem('elsa-ask')!)).toEqual([
      expect.objectContaining({
        mode: 'web',
        text: 'hours',
        web: expect.objectContaining({ answer: 'Open 10-19.' }),
      }),
    ])
  })
})

describe('Settings page', () => {
  it('saves, tests and removes the key, and never shows it', async () => {
    let set = false
    serve((url, init) => {
      if (url === '/api/settings')
        return json({
          perplexity: { set, last4: set ? '1234' : null },
          perplexity_model: 'sonar',
        })
      if (url === '/api/settings/perplexity-key' && init?.method === 'PUT') {
        set = true
        return json({ set: true, last4: '1234' })
      }
      if (url.endsWith('/test')) return json({ ok: true, message: 'The key works.' })
      if (init?.method === 'DELETE') {
        set = false
        return json(null, 204)
      }
      return json({}, 404)
    })
    const { container } = wrap(<SettingsPage />)
    expect(await screen.findByText('No key set.')).toBeInTheDocument()
    const input = screen.getByLabelText('Perplexity key')
    expect(input).toHaveAttribute('type', 'password')
    fireEvent.change(input, { target: { value: 'pplx-SECRET-1234' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('••••1234')).toBeInTheDocument()
    expect(screen.getByLabelText('New Perplexity key')).toHaveValue('')
    expect(container.textContent).not.toContain('SECRET')
    fireEvent.click(screen.getByRole('button', { name: 'Test key' }))
    expect(await screen.findByRole('status')).toHaveTextContent('✓ The key works.')
    fireEvent.click(screen.getByRole('button', { name: 'Remove key' }))
    expect(await screen.findByText('No key set.')).toBeInTheDocument()
    expect(calls.find((c) => c.method === 'PUT')?.body).toEqual({ key: 'pplx-SECRET-1234' })
  })
})

describe('Briefing tiles', () => {
  it('news links open in a new tab, safely', () => {
    wrap(<NewsTile news={dashboard.news} />)
    const tile = screen.getByRole('region', { name: 'News' })
    const link = within(tile).getByRole('link', { name: 'Storm warning for the west coast' })
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    expect(within(tile).getByText('Strong winds expected tonight.')).toBeInTheDocument()
  })

  it('no news yet', () => {
    wrap(<NewsTile news={null} />)
    expect(screen.getByText(/No headlines yet/)).toBeInTheDocument()
  })

  it('dinner: suggest another replaces the idea (no week plan yet)', async () => {
    serve((url) =>
      url.startsWith('/api/food')
        ? json({ detail: 'Not Found' }, 404) // a Pi without the Food tab
        : json({ idea: 'Chicken biryani', line: 'Tonight: Chicken biryani.' }),
    )
    wrap(<DinnerTile dinner={dashboard.briefing!.dinner} today="2026-10-30" />)
    expect(screen.getByText('Lentil soup')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Suggest another' }))
    expect(await screen.findByText('Chicken biryani')).toBeInTheDocument()
    expect(calls.map((c) => c.url)).toContain('/api/dinner/suggest')
  })
})
