import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { periodAt, setPreview } from './ambience/period'
import { mix, SCENES } from './ambience/scenes'
import { SceneArt } from './ambience/SceneArt'
import type { Appearance } from './api/client'
import { DEFAULT_APPEARANCE } from './appearance'
import App from './App'
import DatesBanner from './components/DatesBanner'
import NewsTicker from './components/NewsTicker'
import { setDisplayDevice } from './displayDevice'
import Dashboard from './pages/Dashboard'
import DisplayPage from './pages/DisplayPage'
import NewsPage from './pages/NewsPage'
import SettingsPage from './pages/SettingsPage'
import { dashboard } from './test/fixtures'
import { applyTheme, isDark, setChoice } from './theme'

const at = (h: number, m = 0) => new Date(2026, 9, 30, h, m)

function Where() {
  const l = useLocation()
  return <output aria-label="Location">{l.pathname + l.hash}</output>
}

function wrap(node: ReactNode, path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        {node}
        <Where />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const puts: { url: string; body: unknown }[] = []

function serve(appearance: Partial<Appearance> = {}, extra: Record<string, unknown> = {}) {
  let look = { ...DEFAULT_APPEARANCE, ...appearance }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === 'PUT') {
        const body = JSON.parse(String(init.body))
        puts.push({ url, body })
        if (url === '/api/appearance') look = body
        return new Response(JSON.stringify(body))
      }
      const data: Record<string, unknown> = {
        '/api/dashboard': dashboard,
        '/api/appearance': look,
        '/api/wallpapers': [],
        '/api/profile': { onboarded: true, profile: {} },
        ...extra,
      }
      return url in data
        ? new Response(JSON.stringify(data[url]))
        : new Response('{}', { status: 404 })
    }),
  )
}

beforeEach(() => {
  puts.length = 0
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
  localStorage.clear()
  setPreview(null)
  document.documentElement.className = ''
})

describe('time of day', () => {
  it('has four looks with the agreed boundaries', () => {
    expect([5, 6, 9, 10, 15, 16, 21, 22, 0].map((h) => periodAt(at(h, 59)))).toEqual([
      'night',
      'morning',
      'morning',
      'noon',
      'noon',
      'afternoon',
      'afternoon',
      'night',
      'night',
    ])
  })

  it('Auto is dark at night only; Light and Dark override it', () => {
    setPreview('night')
    expect(isDark('system')).toBe(true)
    setPreview('afternoon')
    expect(isDark('system')).toBe(false)
    expect(isDark('dark')).toBe(true)
    setChoice('light')
    setPreview('night')
    applyTheme()
    expect(document.documentElement).not.toHaveClass('dark')
  })

  it('every scene draws for every period', () => {
    for (const s of SCENES)
      for (const p of ['morning', 'noon', 'afternoon', 'night'] as const) {
        const { container, unmount } = render(<SceneArt scene={s.id} period={p} />)
        expect(container.querySelectorAll('path').length).toBeGreaterThan(2)
        unmount()
      }
    expect(mix('#000000', '#ffffff', 0.5)).toBe('#808080')
  })
})

describe('news ticker and page', () => {
  it('a headline opens the News page at that story; it can be paused', () => {
    wrap(
      <Routes>
        <Route path="/" element={<NewsTicker news={dashboard.news} speed="normal" />} />
        <Route path="/news" element={<p>News page</p>} />
      </Routes>,
    )
    const bar = screen.getByRole('region', { name: 'Headlines' })
    // The second copy (for the seamless loop) is hidden from screen readers and Tab
    const links = within(bar).getAllByRole('link', { name: 'Storm warning for the west coast' })
    expect(links).toHaveLength(1)
    const pause = screen.getByRole('button', { name: 'Pause headlines' })
    fireEvent.click(pause)
    expect(screen.getByRole('button', { name: 'Play headlines' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    fireEvent.click(links[0])
    expect(screen.getByLabelText('Location')).toHaveTextContent('/news#n0')
  })

  it('shows nothing without headlines', () => {
    const { container } = render(<NewsTicker news={null} speed="slow" />)
    expect(container).toBeEmptyDOMElement()
  })

  it('the News page lists every story with a safe link out', async () => {
    serve()
    wrap(<NewsPage />, '/news#n0')
    const story = await screen.findByRole('heading', { name: 'Storm warning for the west coast' })
    expect(story.closest('li')).toHaveAttribute('id', 'n0')
    expect(screen.getByText('Strong winds expected tonight.')).toBeInTheDocument()
    const link = screen.getByRole('link', { name: /Read the full story/ })
    expect(link).toHaveAttribute('href', 'https://www.bbc.co.uk/news/1')
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  })
})

describe('important dates banner', () => {
  const dates = dashboard.important_dates

  it('shows the nearest date, the rest in a popup, and can be hidden', () => {
    render(<DatesBanner dates={dates} days={30} />)
    const banner = screen.getByRole('region', { name: 'Important date' })
    expect(within(banner).getByText('Today')).toBeInTheDocument()
    expect(within(banner).getByText("Sara's birthday 🎉")).toBeInTheDocument()
    expect(within(banner).getByText('Turns 36')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '+1 more' }))
    expect(screen.getByRole('dialog', { name: 'Coming up' })).toBeInTheDocument()
    expect(screen.getByText('Wedding anniversary')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))

    fireEvent.click(screen.getByRole('button', { name: "Hide Sara's birthday until next time" }))
    expect(screen.getByText('Wedding anniversary')).toBeInTheDocument() // the next one
    expect(screen.queryByText(/Sara's birthday/)).not.toBeInTheDocument()
    expect(JSON.parse(localStorage.getItem('elsa-hidden-dates')!)).toEqual([
      "2026-10-30|Sara's birthday",
    ])
  })

  it('respects how far ahead the setting looks (0 = off)', () => {
    const { container, rerender } = render(<DatesBanner dates={dates} days={0} />)
    expect(container).toBeEmptyDOMElement()
    rerender(<DatesBanner dates={dates.slice(1)} days={7} />) // 21 days away
    expect(container).toBeEmptyDOMElement()
  })
})

describe('home screen layout from Settings', () => {
  it('home tiles show, popup tiles become round buttons, off tiles are gone', async () => {
    serve({
      tiles: [
        { id: 'money', place: 'home' },
        { id: 'dinner', place: 'more' },
        { id: 'news', place: 'hidden' },
        { id: 'system', place: 'hidden' },
        { id: 'reminders', place: 'hidden' },
        { id: 'briefing', place: 'hidden' },
        { id: 'week', place: 'hidden' },
      ],
    })
    wrap(<Dashboard />)
    expect(await screen.findByRole('region', { name: 'Expenses' })).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Reminders' })).toBeNull())
    expect(screen.queryByRole('region', { name: 'Dinner' })).toBeNull()
    expect(screen.queryByRole('region', { name: 'News' })).toBeNull()

    const more = screen.getByRole('navigation', { name: 'More' })
    fireEvent.click(within(more).getByRole('button', { name: 'Food today' }))
    const popup = screen.getByRole('dialog', { name: 'Food today' })
    expect(within(popup).getByText('Lentil soup')).toBeInTheDocument()
    expect(within(more).getByRole('link', { name: 'Display' })).toHaveAttribute('href', '/display')
  })

  it('the greeting uses the name from Settings', async () => {
    serve({ name: 'Alex' })
    wrap(<Dashboard />)
    expect(await screen.findByText(/, Alex$/)).toBeInTheDocument()
  })
})

describe('Settings: appearance', () => {
  it('changes save to the Pi straight away', async () => {
    serve()
    wrap(<SettingsPage />)
    fireEvent.click(await screen.findByRole('radio', { name: 'Teal' }))
    await waitFor(() => expect(puts.at(-1)?.body).toMatchObject({ accent: 'teal' }))

    fireEvent.click(screen.getByRole('radio', { name: /Desert dunes/ }))
    await waitFor(() => expect(puts.at(-1)?.body).toMatchObject({ wallpaper: 'scene:dunes' }))

    const where = screen.getByRole('radiogroup', { name: 'Where News goes' })
    fireEvent.click(within(where).getByRole('radio', { name: 'Home' }))
    await waitFor(() =>
      expect((puts.at(-1)?.body as Appearance).tiles).toContainEqual({ id: 'news', place: 'home' }),
    )
    fireEvent.click(screen.getByRole('button', { name: 'Move Briefing down' }))
    await waitFor(() =>
      expect((puts.at(-1)?.body as Appearance).tiles.slice(0, 2).map((t) => t.id)).toEqual([
        'week',
        'briefing',
      ]),
    )

    fireEvent.click(screen.getByRole('switch', { name: 'News ticker along the top' }))
    await waitFor(() => expect(puts.at(-1)?.body).toMatchObject({ ticker: false }))
  })

  it('theme and the display device are this browser only', async () => {
    serve()
    wrap(<SettingsPage />)
    const theme = await screen.findByRole('radiogroup', { name: 'Theme on this device' })
    fireEvent.click(within(theme).getByRole('radio', { name: 'Dark' }))
    expect(localStorage.getItem('elsa-theme')).toBe('dark')
    fireEvent.click(screen.getByRole('switch', { name: 'Use this device as a home display' }))
    expect(localStorage.getItem('elsa-display-device')).toBe('1')
    expect(puts).toEqual([])
  })

  it('the preview shows another time of day until Settings is left', async () => {
    serve()
    const view = wrap(<SettingsPage />)
    const group = await screen.findByRole('radiogroup', { name: 'Preview the time of day' })
    fireEvent.click(within(group).getByRole('radio', { name: 'Night' }))
    expect(isDark('system')).toBe(true)
    view.unmount()
    expect(isDark('system')).toBe(periodAt(new Date()) === 'night')
  })
})

describe('tablet display', () => {
  it('shows the day at a glance; a tap opens the app', async () => {
    serve({ name: 'Alex' })
    wrap(
      <Routes>
        <Route path="/display" element={<DisplayPage />} />
        <Route path="/" element={<p>Home</p>} />
      </Routes>,
      '/display',
    )
    expect(await screen.findByText('07:45')).toBeInTheDocument()
    const today = screen.getByRole('region', { name: 'Today' })
    expect(within(today).getByText('Dentist')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Reminders' })).toHaveTextContent(
      'Pay the electricity bill',
    )
    fireEvent.click(screen.getByText('Friday 30 October'))
    expect(screen.getByLabelText('Location')).toHaveTextContent(/^\/$/)
  })

  it('a display device goes back to the display after the idle time', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    serve({ display_idle_minutes: 1 })
    setDisplayDevice(true)
    wrap(<App />, '/calendar')
    await screen.findByRole('navigation', { name: 'Main' })
    await act(async () => {
      vi.advanceTimersByTime(59_000)
    })
    expect(screen.getByLabelText('Location')).toHaveTextContent('/calendar')
    fireEvent.pointerDown(document.body) // a touch starts the wait again
    await act(async () => {
      vi.advanceTimersByTime(30_000)
    })
    expect(screen.getByLabelText('Location')).toHaveTextContent('/calendar')
    await act(async () => {
      vi.advanceTimersByTime(31_000)
    })
    expect(screen.getByLabelText('Location')).toHaveTextContent('/display')
  })
})

describe('older backend', () => {
  it('the home screen still loads when the Pi has not been updated yet', async () => {
    const { prev_week_to_date, prev_month_to_date, daily, ...oldMoney } = dashboard.money
    void [prev_week_to_date, prev_month_to_date, daily]
    serve({}, { '/api/dashboard': { ...dashboard, money: oldMoney } })
    vi.stubGlobal(
      'fetch',
      ((orig) => async (url: string, init?: RequestInit) =>
        url === '/api/appearance' ? new Response('{}', { status: 404 }) : orig(url, init))(
        globalThis.fetch as (u: string, i?: RequestInit) => Promise<Response>,
      ),
    )
    // Someone who turned the Expenses tile back on
    localStorage.setItem(
      'elsa-appearance',
      JSON.stringify({ tiles: [{ id: 'money', place: 'home' }] }),
    )
    wrap(<App />)
    const tile = await screen.findByRole('region', { name: 'Expenses' })
    expect(within(tile).getByText('2,544.80 kr')).toBeInTheDocument()
    localStorage.removeItem('elsa-appearance')
  })
})
