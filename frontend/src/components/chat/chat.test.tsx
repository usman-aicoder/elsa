import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { CommandCard as Card } from '../../api/client'
import { resetStreams } from '../../api/streams'
import ChatPanel from './ChatPanel'
import CommandCard from './CommandCard'

const base = { type: 'card' as const, confidence: 0.82, warnings: [] }
const props = { today: '2026-10-30', currency: 'SEK', categories: ['groceries', 'transport'] }

const field = (label: string) => screen.getByLabelText(label)
const type = (label: string, value: string) => fireEvent.change(field(label), { target: { value } })
const save = () => fireEvent.click(screen.getByRole('button', { name: 'Save' }))

function renderCard(card: Card) {
  const onConfirm = vi.fn().mockResolvedValue({})
  const onCancel = vi.fn()
  render(<CommandCard card={card} {...props} onConfirm={onConfirm} onCancel={onCancel} />)
  return { onConfirm, onCancel }
}

describe('CommandCard shows each tool as an editable form', () => {
  it('event: fields filled from the proposal, edits are what gets saved', async () => {
    const { onConfirm } = renderCard({
      ...base,
      tool: 'add_event',
      question: 'Add “Dentist” on Sat 31 Oct at 09:00?',
      event: {
        date: '2026-10-31',
        all_day: false,
        start: '09:00:00',
        end: null,
        title: 'Dentist',
        place: 'Odenplan',
      },
    })
    expect(screen.getByText('Add “Dentist” on Sat 31 Oct at 09:00?')).toBeInTheDocument()
    expect(screen.getByText('confidence 82%')).toBeInTheDocument()
    expect(field('Title')).toHaveValue('Dentist')
    expect(field('Date')).toHaveValue('2026-10-31')
    expect(field('Start')).toHaveValue('09:00')
    type('Start', '09:30')
    save()
    await waitFor(() =>
      expect(onConfirm).toHaveBeenCalledWith({
        tool: 'add_event',
        event: {
          date: '2026-10-31',
          all_day: false,
          start: '09:30',
          end: null,
          title: 'Dentist',
          place: 'Odenplan',
        },
      }),
    )
  })

  it('email draft: an address is needed, and Save sends the edited draft', async () => {
    const { onConfirm } = renderCard({
      ...base,
      confidence: null,
      tool: 'draft_mail',
      question: 'Save this email to Lina in your Gmail drafts? It is not sent.',
      warnings: ["I don't know the email address of Lina; type it in."],
      mail_draft: {
        to: '',
        name: 'Lina',
        subject: "I'll be late",
        body: "Hi Lina,\n\nI'll be late.\n\nBest regards",
        reply_to: '',
        written_by: 'qwen',
      },
    })
    const saveDraft = () =>
      fireEvent.click(screen.getByRole('button', { name: 'Save to Gmail drafts' }))
    saveDraft()
    expect(await screen.findByText('Type the email address, like name@example.com.')).toBeVisible()
    expect(onConfirm).not.toHaveBeenCalled()
    type('To (Lina)', 'lina@example.com')
    saveDraft()
    await waitFor(() =>
      expect(onConfirm).toHaveBeenCalledWith({
        tool: 'draft_mail',
        mail_draft: {
          to: 'lina@example.com',
          subject: "I'll be late",
          body: "Hi Lina,\n\nI'll be late.\n\nBest regards",
        },
      }),
    )
  })

  it('reminder: a weekly reminder keeps its weekday and time', async () => {
    const { onConfirm } = renderCard({
      ...base,
      tool: 'add_reminder',
      question: 'Remind you to “plan the week” every Monday at 07:30?',
      reminder: { kind: 'weekly', date: null, weekday: 0, time: '07:30:00', text: 'plan the week' },
    })
    expect(field('Repeats')).toHaveValue('weekly')
    expect(field('Day')).toHaveValue('0')
    type('Day', '1')
    save()
    await waitFor(() =>
      expect(onConfirm).toHaveBeenCalledWith({
        tool: 'add_reminder',
        reminder: { kind: 'weekly', date: null, weekday: 1, time: '07:30', text: 'plan the week' },
      }),
    )
  })

  it('expense: an unknown category must be picked before saving', async () => {
    const { onConfirm } = renderCard({
      ...base,
      tool: 'log_expense',
      question: 'Log 50 SEK, no category, today?',
      warnings: ["'gadgets' is not one of your categories; pick one."],
      expense: { date: '2026-10-30', amount: '50.00', category: '', note: '' },
    })
    expect(screen.getByText(/'gadgets' is not one of your categories/)).toBeInTheDocument()
    expect(field('Amount (SEK)')).toHaveValue('50')
    save()
    expect(await screen.findByText('Choose a category')).toBeInTheDocument()
    expect(onConfirm).not.toHaveBeenCalled()
    type('Category', 'groceries')
    save()
    await waitFor(() =>
      expect(onConfirm).toHaveBeenCalledWith({
        tool: 'log_expense',
        expense: { date: '2026-10-30', amount: '50', category: 'groceries', note: '' },
      }),
    )
  })

  it('note: the text can be corrected', async () => {
    const { onConfirm } = renderCard({
      ...base,
      tool: 'add_note',
      question: 'Save this note?',
      note: { text: 'wifi code 1234' },
    })
    type('Something to remember', 'wifi code is 1234')
    save()
    await waitFor(() =>
      expect(onConfirm).toHaveBeenCalledWith({
        tool: 'add_note',
        note: { text: 'wifi code is 1234' },
      }),
    )
  })

  it('read: asks before running, and No cancels', () => {
    const { onConfirm, onCancel } = renderCard({
      ...base,
      confidence: 0.35,
      tool: 'list_events',
      question: 'Show events for this week?',
      read_args: { range: 'this week' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'No' }))
    expect(onCancel).toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Yes, show me' }))
    expect(onConfirm).toHaveBeenCalledWith({
      tool: 'list_events',
      read_args: { range: 'this week' },
    })
  })

  it('Cancel on a write card saves nothing', () => {
    const { onConfirm, onCancel } = renderCard({
      ...base,
      tool: 'add_note',
      question: 'Save this note?',
      note: { text: 'x' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(onCancel).toHaveBeenCalled()
    expect(onConfirm).not.toHaveBeenCalled()
  })
})

describe('ChatPanel round trip', () => {
  const calls: { url: string; body: unknown }[] = []
  const replies: Record<string, unknown> = {
    '/api/command': {
      id: 'c-12345678',
      text: 'I spent 240 on groceries',
      confidence: 0.9,
      latency_ms: 1200,
      items: [
        {
          ...base,
          tool: 'log_expense',
          question: 'Log 240 SEK, groceries, today?',
          expense: { date: '2026-10-30', amount: '240.00', category: 'groceries', note: '' },
        },
      ],
      trace: {
        guard: null,
        needle_calls: [{ name: 'log_expense', arguments: { amount: 240, category: 'groceries' } }],
        confidence: 0.9,
        reasoning: null,
        ungrounded: [],
        negation: false,
        policy: { refuse_below: 0.1, read_auto_at: 0.4, note_auto_at: 0.7 },
        decisions: [
          {
            action: 'card',
            tool: 'log_expense',
            args: { amount: 240, category: 'groceries' },
            reason: 'ok',
            warnings: [],
          },
        ],
        fixes: [{ tool: 'log_expense', arg: 'category', before: null, after: 'groceries' }],
      },
    },
    '/api/command/confirm': {
      type: 'saved',
      tool: 'log_expense',
      entry_id: 'x-abcd',
      message: 'Logged 200.00 SEK on groceries.',
    },
    '/api/preferences': { expense_categories: ['groceries'], dinner_ideas: [], news_feeds: [] },
  }

  beforeEach(() => {
    calls.length = 0
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        calls.push({ url, body: init?.body ? JSON.parse(String(init.body)) : undefined })
        const reply = replies[url]
        return new Response(JSON.stringify(reply ?? {}), { status: reply ? 200 : 404 })
      }),
    )
  })
  afterEach(() => vi.unstubAllGlobals())

  it('sends the sentence, shows the card, saves the edited amount', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ChatPanel />
      </QueryClientProvider>,
    )
    type('Command', 'I spent 240 on groceries')
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Log 240 SEK, groceries, today?')).toBeInTheDocument()
    fireEvent.click(screen.getByText('How Elsa decided'))
    expect(screen.getByText('confidence 0.90 · 1200 ms')).toBeInTheDocument()
    expect(
      screen.getByText('log_expense {"amount":240,"category":"groceries"}'),
    ).toBeInTheDocument()
    expect(screen.getByText('log_expense.category: null → "groceries"')).toBeInTheDocument()
    const form = screen.getByRole('form', { name: 'Add expense' })
    fireEvent.change(within(form).getByLabelText('Amount (SEK)'), { target: { value: '200' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('✓ Logged 200.00 SEK on groceries.')).toBeInTheDocument()
    expect(calls.find((c) => c.url === '/api/command')?.body).toEqual({
      text: 'I spent 240 on groceries',
    })
    expect(calls.find((c) => c.url === '/api/command/confirm')?.body).toEqual({
      command_id: 'c-12345678',
      tool: 'log_expense',
      expense: { date: '2026-10-30', amount: '200', category: 'groceries', note: '' },
    })
  })
})

describe('ChatPanel, Phase 5', () => {
  beforeEach(() => resetStreams())
  afterEach(() => vi.unstubAllGlobals())

  function serveReplies(replies: Record<string, () => Response>) {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => (replies[url] ?? (() => new Response('{}', { status: 404 })))()),
    )
  }
  const trace = {
    guard: null,
    needle_calls: [],
    confidence: 0.05,
    reasoning: null,
    ungrounded: [],
    negation: false,
    policy: { refuse_below: 0.1, read_auto_at: 0.4, note_auto_at: 0.7 },
    decisions: [],
    fixes: [],
  }
  const reply = (id: string, text: string, items: unknown[]) => () =>
    new Response(JSON.stringify({ id, text, confidence: 0.05, latency_ms: 900, items, trace }))

  function renderPanel() {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ChatPanel />
      </QueryClientProvider>,
    )
  }
  function ask(text: string) {
    type('Command', text)
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  }

  it('a question streams its answer from Qwen', async () => {
    serveReplies({
      '/api/command': reply('c-1', 'how much this month?', [
        { type: 'result', tool: 'ask_assistant', title: 'Question', ask: 'how much this month?' },
      ]),
      '/api/chat': () => new Response('You spent 2544.80 SEK this month.'),
      '/api/preferences': () => new Response('{"expense_categories": []}'),
    })
    renderPanel()
    ask('how much this month?')
    expect(await screen.findByText('You spent 2544.80 SEK this month.')).toBeInTheDocument()
  })

  it('a web search runs only after Yes', async () => {
    const fetched: string[] = []
    serveReplies({
      '/api/command': reply('c-2', 'search the web for opening hours', [
        {
          type: 'card',
          tool: 'web_search',
          question: 'Search the web for “opening hours”? (This is sent to Perplexity.)',
          confidence: 0.9,
          warnings: [],
          read_args: { query: 'opening hours' },
        },
      ]),
      '/api/command/confirm': () =>
        new Response(
          JSON.stringify({
            type: 'result',
            tool: 'web_search',
            title: 'Web search',
            search: 'opening hours',
          }),
        ),
      '/api/search': () => {
        fetched.push('search')
        return new Response(
          JSON.stringify({ query: 'opening hours', answer: 'Open 10-19.', sources: [] }),
        )
      },
      '/api/preferences': () => new Response('{"expense_categories": []}'),
    })
    renderPanel()
    ask('search the web for opening hours')
    expect(await screen.findByText(/This is sent to Perplexity/)).toBeInTheDocument()
    expect(fetched).toEqual([])
    fireEvent.click(screen.getByRole('button', { name: 'Yes, search' }))
    expect(await screen.findByText('Open 10-19.')).toBeInTheDocument()
    expect(fetched).toEqual(['search'])
  })
})
