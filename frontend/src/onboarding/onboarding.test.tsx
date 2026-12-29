import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import App from '../App'
import BudgetBar from '../components/BudgetBar'
import DatesTile from '../components/DatesTile'
import ThemeToggle from '../components/ThemeToggle'
import { dashboard } from '../test/fixtures'
import { checkBudget, checkDates, checkFamily, emptyDate, fromProfile, toProfile } from './draft'

const empty = { family: [], monthly_budget: null, important_dates: [], notes: [] }

const LIBRARY = [
  { name: 'Oatmeal with berries', meals: ['breakfast'], calories: 350, ingredients: [], steps: [] },
  { name: 'Chicken wrap', meals: ['lunch'], calories: 520, ingredients: [], steps: [] },
]

function serve(onboarded: boolean) {
  const puts: unknown[] = []
  let state = { onboarded, profile: empty as unknown }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url === '/api/profile' && init?.method === 'PUT') {
        const body = JSON.parse(String(init.body))
        puts.push(body)
        state = { onboarded: true, profile: body }
        return new Response(JSON.stringify(state))
      }
      if (url === '/api/profile') return new Response(JSON.stringify(state))
      if (url === '/api/food/library') return new Response(JSON.stringify(LIBRARY))
      if (url === '/api/food/setup') {
        puts.push({ food: JSON.parse(String(init?.body)) })
        return new Response('{}')
      }
      if (url === '/api/dashboard') return new Response(JSON.stringify(dashboard))
      return new Response('{}', { status: 404 })
    }),
  )
  return puts
}

function renderApp(path = '/') {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const next = () => fireEvent.click(screen.getByRole('button', { name: 'Next' }))
const type = (label: string, value: string, i = 0) =>
  fireEvent.change(screen.getAllByLabelText(label)[i], { target: { value } })

afterEach(() => vi.unstubAllGlobals())

describe('first-time onboarding', () => {
  it(
    'asks the questions before anything else and saves the answers',
    { timeout: 15000 },
    async () => {
      const puts = serve(false)
      renderApp('/expenses')
      // the whole app loads first: give it time when every test file runs at once
      expect(
        await screen.findByRole('heading', { name: 'Welcome to Elsa' }, { timeout: 5000 }),
      ).toBeInTheDocument()
      expect(screen.queryByRole('navigation', { name: 'Main' })).not.toBeInTheDocument()

      fireEvent.click(screen.getByRole('button', { name: "Let's start" }))
      expect(screen.getByRole('heading', { name: 'Family' })).toHaveFocus()
      type('Name', 'Sara')
      type('Relation (optional)', 'wife')
      type('Birthday (optional)', '1990-11-02')
      fireEvent.click(screen.getByRole('button', { name: '+ Add a person' }))
      type('Name', 'Adam', 1)
      next()

      expect(screen.getByRole('heading', { name: 'Budget' })).toBeInTheDocument()
      type('Monthly budget (SEK)', '-5')
      next()
      expect(screen.getByText('Enter an amount above 0, or skip')).toBeInTheDocument()
      type('Monthly budget (SEK)', '15000')
      next()

      type('What is it?', 'Wedding anniversary')
      fireEvent.change(screen.getByLabelText('Month'), { target: { value: '11' } })
      type('Day', '31')
      next()
      expect(screen.getByText('Pick a real day')).toBeInTheDocument() // 31 November
      type('Day', '20')
      type('Year it started (optional)', '2015')
      next()

      fireEvent.click(screen.getByRole('button', { name: 'Skip' })) // notes
      expect(screen.getByRole('heading', { name: 'Food' })).toHaveFocus()
      fireEvent.click(await screen.findByLabelText('Chicken wrap'))
      type('Something else you eat', 'Nihari')
      fireEvent.click(screen.getByRole('button', { name: 'Add' }))
      expect(screen.getByLabelText('Nihari (dinner)')).toBeChecked()
      next()
      const review = screen.getByRole('heading', { name: 'Check and save' })
      expect(review).toBeInTheDocument()
      expect(screen.getByText('Wedding anniversary')).toBeInTheDocument()
      expect(screen.getByText('Skipped')).toBeInTheDocument()

      expect(screen.getByText('Chicken wrap')).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: 'Save' }))
      await waitFor(() => expect(puts).toHaveLength(2))
      expect(puts[1]).toEqual({
        food: { foods: [{ name: 'Chicken wrap' }, { name: 'Nihari', meals: ['dinner'] }] },
      })
      expect(puts[0]).toEqual({
        family: [
          { name: 'Sara', relation: 'wife', birthday: '1990-11-02' },
          { name: 'Adam', relation: '', birthday: null },
        ],
        monthly_budget: '15000',
        important_dates: [{ label: 'Wedding anniversary', month: 11, day: 20, year: 2015 }],
        notes: [],
      })
      expect(await screen.findByRole('navigation', { name: 'Main' })).toBeInTheDocument()
    },
  )

  it('skipping every step still finishes onboarding', async () => {
    const puts = serve(false)
    renderApp()
    fireEvent.click(await screen.findByRole('button', { name: "Let's start" }))
    for (let i = 0; i < 5; i++) fireEvent.click(screen.getByRole('button', { name: 'Skip' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(puts).toEqual([empty]))
  })

  it('once done, the app opens normally', async () => {
    serve(true)
    renderApp()
    expect(await screen.findByRole('navigation', { name: 'Main' })).toBeInTheDocument()
    expect(screen.queryByText('Welcome to Elsa')).not.toBeInTheDocument()
  })
})

describe('draft checks', () => {
  it('ignores empty rows and round-trips a saved profile', () => {
    const saved = {
      family: [{ name: 'Sara', relation: 'wife', birthday: '1990-11-02' }],
      monthly_budget: '15000.00',
      important_dates: [{ label: 'Anniversary', month: 2, day: 29, year: null }],
      notes: ['Vegetarian Mondays'],
    }
    const draft = fromProfile(saved)
    draft.dates.push(emptyDate())
    expect(toProfile(draft)).toEqual({ ...saved, monthly_budget: '15000' })
  })

  it('rejects what the file format cannot hold', () => {
    expect(checkFamily([{ name: 'A | B', relation: '', birthday: '' }])).toHaveProperty(
      'family.0.name',
    )
    expect(checkFamily([{ name: '', relation: 'son', birthday: '' }])).toHaveProperty(
      'family.0.name',
    )
    expect(checkBudget('12.345')).toHaveProperty('budget')
    expect(checkBudget('')).toEqual({})
    expect(checkDates([{ label: 'x', month: '2', day: '29', year: '' }])).toEqual({})
    expect(checkDates([{ label: 'x', month: '2', day: '29', year: '2023' }])).toHaveProperty(
      'dates.0.day',
    )
  })
})

describe('dashboard additions', () => {
  it('important dates: today is highlighted, ages shown', () => {
    render(
      <MemoryRouter>
        <DatesTile dates={dashboard.important_dates} />
      </MemoryRouter>,
    )
    const tile = screen.getByRole('region', { name: 'Important dates' })
    expect(within(tile).getByText("Sara's birthday")).toBeInTheDocument()
    expect(within(tile).getByText(/Today/)).toBeInTheDocument()
    expect(within(tile).getByText('· 36 years')).toBeInTheDocument()
    expect(within(tile).getByText(/In 21 days/)).toBeInTheDocument()
  })

  it('budget: left, and over budget said in words', () => {
    const { rerender } = render(<BudgetBar budget={dashboard.budget!} currency="SEK" />)
    expect(screen.getByText('12,455.20 kr left')).toBeInTheDocument()
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '17')
    rerender(
      <BudgetBar
        budget={{ monthly: '2000', spent: '2544.80', left: '-544.80', percent: 127 }}
        currency="SEK"
      />,
    )
    expect(screen.getByText('⚠ Over by 544.80 kr')).toBeInTheDocument()
  })
})

describe('dark mode', () => {
  afterEach(() => {
    localStorage.clear()
    document.documentElement.classList.remove('dark')
  })

  it('cycles Auto → Light → Dark → Auto and remembers the choice', () => {
    render(<ThemeToggle />)
    const button = () => screen.getByRole('button', { name: /^Theme:/ })
    expect(button()).toHaveTextContent('Auto')
    fireEvent.click(button())
    expect(button()).toHaveTextContent('Light')
    expect(document.documentElement).not.toHaveClass('dark')
    fireEvent.click(button())
    expect(button()).toHaveTextContent('Dark')
    expect(document.documentElement).toHaveClass('dark')
    expect(localStorage.getItem('elsa-theme')).toBe('dark')
    fireEvent.click(button())
    expect(button()).toHaveTextContent('Auto')
    expect(localStorage.getItem('elsa-theme')).toBeNull()
  })
})
