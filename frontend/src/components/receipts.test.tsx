import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ReceiptUpload from './ReceiptUpload'

const CATEGORIES = ['groceries', 'home', 'other']

const draft = {
  draft_id: 'd-0123456789ab',
  store: 'ICA Maxi',
  date: '2026-10-28',
  total: '30.40',
  currency: 'SEK',
  items: [
    { name: 'Mjölk', qty: '1', amount: '14.90', category: 'groceries' },
    { name: 'Diskmedel', qty: '1', amount: '15.50', category: 'home' },
  ],
  warnings: ['The date is a guess; check it.'],
  method: 'ocr',
  file_kind: 'image',
  text: 'ICA Maxi\nMjölk 14,90',
}

const saved = {
  receipt: {
    id: 'b-a1b2',
    date: '2026-10-28',
    total: '30.40',
    currency: 'SEK',
    store: 'ICA Maxi',
    file: 'receipts/2026/10/b-a1b2.jpg',
    expense_ids: ['x-1111'],
    items: draft.items,
  },
  expenses: [
    {
      id: 'x-1111',
      date: '2026-10-28',
      amount: '30.40',
      currency: 'SEK',
      category: 'groceries',
      note: 'ICA Maxi',
    },
  ],
}

const json = (data: unknown, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(data), { status })

const sent: { url: string; method?: string; body?: unknown }[] = []

function serve(extra: (url: string, init?: RequestInit) => Response | undefined = () => undefined) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      sent.push({ url, method: init?.method, body: init?.body })
      const custom = extra(url, init)
      if (custom) return custom
      if (url === '/api/receipts/status')
        return json({ photos: true, pdf: true, languages: ['eng', 'swe'], frontier: false })
      if (url === '/api/receipts/scan') return json(draft)
      if (url === '/api/receipts') return json(saved, init?.method === 'POST' ? 201 : 200)
      return json({}, 404)
    }),
  )
}

function wrap(node: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>)
}

afterEach(() => {
  cleanup()
  sent.length = 0
  vi.unstubAllGlobals()
})

describe('receipts', () => {
  it('uploads a photo, shows what was read to check, and saves only on Save', async () => {
    serve()
    wrap(<ReceiptUpload categories={CATEGORIES} currency="SEK" />)
    const file = new File(['x'], 'receipt.jpg', { type: 'image/jpeg' })
    fireEvent.change(screen.getByLabelText('Receipt photo or PDF'), { target: { files: [file] } })

    expect(await screen.findByRole('form', { name: 'Check the receipt' })).toBeTruthy()
    expect(screen.getByText('The date is a guess; check it.')).toBeTruthy()
    expect((screen.getByLabelText('Item 1 name') as HTMLInputElement).value).toBe('Mjölk')
    expect(sent.some((c) => c.url === '/api/receipts' && c.method === 'POST')).toBe(false)

    fireEvent.change(screen.getByLabelText('Item 1 amount'), { target: { value: '15,90' } })
    fireEvent.click(screen.getByRole('switch', { name: /Split into one expense per category/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Save receipt' }))

    await waitFor(() => expect(screen.getByRole('status').textContent).toMatch(/Saved ICA Maxi/))
    const post = sent.find((c) => c.url === '/api/receipts' && c.method === 'POST')!
    const body = JSON.parse(String(post.body))
    expect(body.draft_id).toBe('d-0123456789ab')
    expect(body.split).toBe(true)
    expect(body.items[0]).toMatchObject({ name: 'Mjölk', amount: 15.9, category: 'groceries' })
  })

  it('reads one receipt again with the frontier model only when asked, after a confirm', async () => {
    const better = { ...draft, store: 'ICA Maxi (frontier)', method: 'frontier', warnings: [] }
    serve((url) => {
      if (url === '/api/receipts/status')
        return json({
          photos: true,
          pdf: true,
          languages: ['swe'],
          frontier: false,
          frontier_ready: true,
        })
      if (url === `/api/receipts/pending/${draft.draft_id}/frontier`) return json(better)
      return undefined
    })
    vi.stubGlobal(
      'confirm',
      vi.fn(() => true),
    )
    wrap(<ReceiptUpload categories={CATEGORIES} currency="SEK" />)
    fireEvent.change(screen.getByLabelText('Receipt photo or PDF'), {
      target: { files: [new File(['x'], 'r.jpg', { type: 'image/jpeg' })] },
    })
    const button = await screen.findByRole('button', { name: 'Read again with the frontier model' })
    expect(sent.some((c) => c.url.endsWith('/frontier'))).toBe(false) // nothing sent yet
    fireEvent.click(button)
    await waitFor(() =>
      expect((screen.getByLabelText('Store') as HTMLInputElement).value).toBe(
        'ICA Maxi (frontier)',
      ),
    )
    expect(screen.getByText(/Read by your frontier model/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Read again with the frontier model' })).toBeNull()
  })

  it('refuses an item whose category is not one of mine', async () => {
    serve()
    wrap(<ReceiptUpload categories={['groceries', 'other']} currency="SEK" />)
    fireEvent.change(screen.getByLabelText('Receipt photo or PDF'), {
      target: { files: [new File(['x'], 'r.jpg', { type: 'image/jpeg' })] },
    })
    await screen.findByRole('form', { name: 'Check the receipt' })
    fireEvent.click(screen.getByRole('button', { name: 'Save receipt' }))
    expect((await screen.findByRole('alert')).textContent).toMatch(
      /Choose a category for “Diskmedel”/,
    )
  })

  it('shows why a receipt could not be read, and what to do', async () => {
    serve((url) =>
      url === '/api/receipts/scan' ? json({ detail: 'That file is not a photo.' }, 415) : undefined,
    )
    wrap(<ReceiptUpload categories={CATEGORIES} currency="SEK" />)
    fireEvent.change(screen.getByLabelText('Receipt photo or PDF'), {
      target: { files: [new File(['x'], 'r.txt', { type: 'text/plain' })] },
    })
    expect((await screen.findByRole('alert')).textContent).toMatch(/not a photo/)
  })

  it('says when photos cannot be read on this Pi', async () => {
    serve((url) =>
      url === '/api/receipts/status'
        ? json({ photos: false, pdf: true, languages: [], frontier: false })
        : undefined,
    )
    wrap(<ReceiptUpload categories={CATEGORIES} currency="SEK" />)
    expect((await screen.findByRole('alert')).textContent).toMatch(/Tesseract is not installed/)
  })
})

describe('receipts are managed from the expense', () => {
  const month = new Date().toISOString().slice(0, 7)
  const expense = (id: string, receipt_id: string | null) => ({
    id,
    date: `${month}-02`,
    amount: '30.40',
    currency: 'SEK',
    category: 'groceries',
    note: 'ICA Maxi',
    receipt_id,
  })

  async function openExpenses(
    handler: (url: string, init?: RequestInit) => Response | undefined = () => undefined,
  ) {
    const { default: ExpensesPage } = await import('../pages/ExpensesPage')
    const { dashboard } = await import('../test/fixtures')
    const { MemoryRouter } = await import('react-router')
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        sent.push({ url, method: init?.method, body: init?.body })
        const custom = handler(url, init)
        if (custom) return custom
        if (url === '/api/dashboard') return json(dashboard)
        if (url.startsWith('/api/expenses/summary'))
          return json({ start: `${month}-01`, end: `${month}-28`, total: '60.80', by_category: [] })
        if (url.startsWith('/api/expenses?'))
          return json([expense('x-1111', 'b-a1b2'), expense('x-2222', null)])
        if (url.startsWith('/api/receipts?')) return json([saved.receipt])
        if (url === '/api/receipts/status')
          return json({ photos: true, pdf: true, languages: ['swe'], frontier: false })
        if (url === '/api/receipts/scan') return json(draft)
        if (url === '/api/preferences')
          return json({ expense_categories: CATEGORIES, dinner_ideas: [], news_feeds: [] })
        if (url === '/api/receipts' && init?.method === 'POST') return json(saved, 201)
        return json([], 200)
      }),
    )
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <ExpensesPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )
  }

  it('shows a Receipt button on a linked expense, and no separate list of receipts', async () => {
    await openExpenses()
    const buttons = await screen.findAllByRole('button', { name: /Receipt · 2 items/ })
    expect(buttons).toHaveLength(1) // only the linked expense has one
    expect(screen.queryByRole('region', { name: 'Receipts' })).toBeNull()
    fireEvent.click(buttons[0])
    expect(await screen.findByText(/From the receipt at ICA Maxi/)).toBeTruthy()
    expect(screen.getAllByText('Diskmedel').length).toBeGreaterThan(0)
  })

  it('adds a receipt later to an expense that has none, without changing the expense', async () => {
    await openExpenses()
    fireEvent.click(await screen.findByRole('button', { name: 'Add a receipt to groceries 30.40' }))
    const upload = await screen.findAllByLabelText('Receipt photo or PDF')
    fireEvent.change(upload[upload.length - 1], {
      target: { files: [new File(['x'], 'r.jpg', { type: 'image/jpeg' })] },
    })
    expect(await screen.findByText(/The expense itself is not changed/)).toBeTruthy()
    expect(screen.queryByRole('switch', { name: /Split into one expense per category/ })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Save receipt' }))
    await waitFor(() =>
      expect(sent.some((c) => c.url === '/api/receipts' && c.method === 'POST')).toBe(true),
    )
    const post = sent.find((c) => c.url === '/api/receipts' && c.method === 'POST')!
    expect(JSON.parse(String(post.body))).toMatchObject({
      expense_id: 'x-2222',
      replace: false,
      split: false,
      draft_id: 'd-0123456789ab',
    })
  })

  it('replaces a receipt: the new one is saved with replace on', async () => {
    await openExpenses()
    fireEvent.click(await screen.findByRole('button', { name: /Receipt · 2 items/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Replace the receipt…' }))
    const upload = await screen.findAllByLabelText('Receipt photo or PDF')
    fireEvent.change(upload[upload.length - 1], {
      target: { files: [new File(['x'], 'r.jpg', { type: 'image/jpeg' })] },
    })
    expect(await screen.findByText(/in place of its current receipt/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Save receipt' }))
    await waitFor(() =>
      expect(sent.some((c) => c.url === '/api/receipts' && c.method === 'POST')).toBe(true),
    )
    const post = sent.find((c) => c.url === '/api/receipts' && c.method === 'POST')!
    expect(JSON.parse(String(post.body))).toMatchObject({ expense_id: 'x-1111', replace: true })
  })

  it('removes a receipt after a confirm, keeping the expense', async () => {
    vi.stubGlobal(
      'confirm',
      vi.fn(() => true),
    )
    await openExpenses((url, init) =>
      url.startsWith('/api/receipts/b-a1b2') && init?.method === 'DELETE'
        ? json(null, 204)
        : undefined,
    )
    fireEvent.click(await screen.findByRole('button', { name: /Receipt · 2 items/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Remove the receipt' }))
    await waitFor(() =>
      expect(
        sent.some((c) => c.url === '/api/receipts/b-a1b2?expenses=false' && c.method === 'DELETE'),
      ).toBe(true),
    )
  })
  it('puts an optional receipt on the expense being logged, in one form', async () => {
    await openExpenses((url, init) =>
      url === '/api/expenses' && init?.method === 'POST'
        ? json(expense('x-3333', null), 201)
        : undefined,
    )
    const forms = await screen.findAllByRole('form', { name: 'Add expense' })
    const form = within(forms[0])
    expect(screen.queryByRole('heading', { name: 'Add a receipt' })).toBeNull() // one form now
    await form.findByRole('option', { name: 'groceries' }) // the categories have loaded
    fireEvent.change(form.getByLabelText(/Amount/), { target: { value: '30,40' } })
    fireEvent.change(form.getByLabelText('Category'), { target: { value: 'groceries' } })
    fireEvent.change(form.getByLabelText('Receipt photo or PDF'), {
      target: { files: [new File(['x'], 'ica.jpg', { type: 'image/jpeg' })] },
    })
    expect(form.getByText('ica.jpg')).toBeTruthy()
    fireEvent.click(form.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText(/The expense itself is not changed/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Save receipt' }))
    await waitFor(() =>
      expect(sent.some((c) => c.url === '/api/receipts' && c.method === 'POST')).toBe(true),
    )
    const post = sent.find((c) => c.url === '/api/receipts' && c.method === 'POST')!
    expect(JSON.parse(String(post.body))).toMatchObject({ expense_id: 'x-3333', replace: false })
  })

  it('lets the receipt make the expense when the amount is left empty', async () => {
    await openExpenses()
    const form = within((await screen.findAllByRole('form', { name: 'Add expense' }))[0])
    fireEvent.change(form.getByLabelText('Receipt photo or PDF'), {
      target: { files: [new File(['x'], 'ica.jpg', { type: 'image/jpeg' })] },
    })
    fireEvent.click(form.getByRole('button', { name: 'Save' }))
    expect(await screen.findByRole('form', { name: 'Check the receipt' })).toBeTruthy()
    expect(sent.some((c) => c.url === '/api/expenses' && c.method === 'POST')).toBe(false)
    fireEvent.click(screen.getByRole('button', { name: 'Save receipt' }))
    await waitFor(() =>
      expect(sent.some((c) => c.url === '/api/receipts' && c.method === 'POST')).toBe(true),
    )
    const post = sent.find((c) => c.url === '/api/receipts' && c.method === 'POST')!
    expect(JSON.parse(String(post.body)).expense_id).toBeUndefined()
  })
})
