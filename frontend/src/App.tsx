import { Settings } from 'lucide-react'
import { Link, Navigate, Route, Routes, useLocation } from 'react-router'
import Backdrop from './ambience/Backdrop'
import { useAppearance, useApplyAppearance } from './appearance'
import AskWidget, { AskRoute } from './components/chat/AskWidget'
import MainNav from './components/MainNav'
import SideNav from './components/SideNav'
import NewsTicker from './components/NewsTicker'
import ThemeToggle from './components/ThemeToggle'
import ErrorBoundary from './components/ui/ErrorBoundary'
import { useReturnToDisplay } from './displayDevice'
import { useDashboard } from './hooks/useDashboard'
import { useProfile } from './hooks/useProfile'
import CalendarPage from './pages/CalendarPage'
import CirclesPage from './pages/CirclesPage'
import FoodPage from './pages/FoodPage'
import GroceryPage from './pages/GroceryPage'
import HealthPage from './pages/HealthPage'
import Dashboard from './pages/Dashboard'
import DisplayPage from './pages/DisplayPage'
import ExpensesPage from './pages/ExpensesPage'
import NewsPage from './pages/NewsPage'
import NotesPage from './pages/NotesPage'
import Onboarding from './pages/Onboarding'
import RemindersPage from './pages/RemindersPage'
import SettingsPage from './pages/SettingsPage'

export default function App() {
  const profile = useProfile()
  const appearance = useAppearance()
  const dash = useDashboard()
  const { pathname } = useLocation()
  useApplyAppearance(appearance)
  // First time: the questions come before anything else. If the profile cannot be loaded
  // (e.g. an older backend), the app works as before rather than locking the user out.
  const firstTime = profile.data?.onboarded === false
  useReturnToDisplay(appearance.display_idle_minutes, firstTime)
  if (firstTime && pathname !== '/welcome') return <Navigate to="/welcome" replace />

  if (pathname === '/display') {
    return (
      <>
        <Backdrop />
        <ErrorBoundary key={pathname} label="The display">
          <DisplayPage />
        </ErrorBoundary>
      </>
    )
  }

  return (
    <>
      <Backdrop />
      {appearance.ticker && !firstTime && (
        <div className="sticky top-0 z-20">
          <NewsTicker news={dash.data?.news} speed={appearance.ticker_speed} />
        </div>
      )}
      <div className="mx-auto max-w-7xl px-4 pt-4 sm:px-6 sm:pt-6 lg:px-8 xl:flex xl:max-w-[96rem] xl:items-start xl:gap-8">
        {!firstTime && <SideNav ticker={appearance.ticker} />}
        <div className="min-w-0 flex-1 pb-40 md:pb-28">
          <header className="mb-4 flex items-center gap-4 sm:mb-6">
            <Link
              to="/"
              className={`on-backdrop text-lg font-semibold uppercase tracking-[0.28em] sm:text-xl ${
                firstTime ? '' : 'xl:hidden'
              }`}
            >
              Elsa
            </Link>
            {!firstTime && <MainNav />}
            <div className="ml-auto flex items-center gap-2">
              <ThemeToggle compact />
              {!firstTime && (
                <Link
                  to="/settings"
                  aria-label="Settings"
                  className="surface grid size-10 place-items-center rounded-full text-slate-700 transition hover:text-slate-900"
                >
                  <Settings className="size-[18px]" aria-hidden="true" />
                </Link>
              )}
            </div>
          </header>
          <ErrorBoundary key={pathname} label="This page">
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/calendar" element={<CalendarPage />} />
              <Route path="/reminders" element={<RemindersPage />} />
              <Route path="/expenses" element={<ExpensesPage />} />
              <Route path="/notes" element={<NotesPage />} />
              <Route path="/circles" element={<CirclesPage />} />
              <Route path="/food" element={<FoodPage />} />
              <Route path="/groceries" element={<GroceryPage />} />
              <Route path="/health/:person?" element={<HealthPage />} />
              <Route path="/chat" element={<AskRoute />} />
              <Route path="/news" element={<NewsPage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route
                path="/welcome"
                element={
                  profile.isPending ? (
                    <p className="on-backdrop-muted">Loading…</p>
                  ) : (
                    <Onboarding profile={profile.data?.profile} firstTime={firstTime} />
                  )
                }
              />
            </Routes>
          </ErrorBoundary>
        </div>
      </div>
      {!firstTime && <AskWidget />}
    </>
  )
}
