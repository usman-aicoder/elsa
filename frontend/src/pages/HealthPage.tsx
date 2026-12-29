import { ArrowLeft, ChevronRight } from 'lucide-react'
import { Link, useParams } from 'react-router'
import type { PersonHealth } from '../api/client'
import ReportCard from '../components/health/ReportCard'
import PageHeader from '../components/PageHeader'
import { Empty, type Tone } from '../components/Tile'
import { useHealth } from '../hooks/useHealth'

// each person keeps one colour, by their place in the family list
const AVATAR: Tone[] = ['water', 'food', 'move', 'streak']
const to = (name: string) => `/health/${encodeURIComponent(name)}`

/** Health for the family in the profile: first only the names, then a person's report card. */
export default function HealthPage() {
  const health = useHealth()
  const { person } = useParams()
  const people = health.data?.people ?? []
  const chosen = person
    ? people.find((p) => p.name.toLowerCase() === person.toLowerCase())
    : undefined

  if (person && health.data) {
    return (
      <main className="space-y-5">
        <nav aria-label="People" className="flex flex-wrap items-center gap-2">
          <Link
            to="/health"
            className="surface inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-sm font-medium text-slate-700 hover:text-slate-900"
          >
            <ArrowLeft className="size-4" aria-hidden="true" />
            Everyone
          </Link>
          <div className="ml-auto flex flex-wrap gap-2">
            {people.map((p) => {
              const here = p.name === chosen?.name
              return (
                <Link
                  key={p.name}
                  to={to(p.name)}
                  aria-current={here ? 'page' : undefined}
                  className={`rounded-full px-3.5 py-2 text-sm font-medium transition ${
                    here
                      ? 'surface-strong text-slate-900'
                      : 'surface text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {p.name}
                </Link>
              )
            })}
          </div>
        </nav>
        {chosen ? (
          <ReportCard key={chosen.name} p={chosen} />
        ) : (
          <Empty>There is no {person} in the family list.</Empty>
        )}
      </main>
    )
  }

  return (
    <main>
      <PageHeader
        title="Health"
        tagline={['Eat', 'Move', 'Rest']}
        subtitle="Open a person's report card."
      />
      {health.isPending && <Empty>Loading…</Empty>}
      {health.data && people.length === 0 && (
        <Empty>Add your family in Settings → Profile to start.</Empty>
      )}
      <ul className="grid gap-4 sm:grid-cols-2 sm:gap-5 lg:grid-cols-3">
        {people.map((p, i) => (
          <li key={p.name}>
            <Person p={p} tone={AVATAR[i % AVATAR.length]} />
          </li>
        ))}
      </ul>
      {people.length > 0 && (
        <p className="on-backdrop-muted mt-6 max-w-2xl text-sm leading-relaxed">
          Logging also works in chat or Telegram: “my weight is 82 kg”, “breakfast: two eggs and
          toast”, “drank 2 glasses of water”. In Telegram each chat sees only its own person.
        </p>
      )}
    </main>
  )
}

function Person({ p, tone }: { p: PersonHealth; tone: Tone }) {
  return (
    <Link
      to={to(p.name)}
      aria-label={`${p.name}'s report card`}
      className={`surface tone-${tone} tone-card group flex items-center gap-4 rounded-[1.75rem] p-5 transition hover:-translate-y-0.5 sm:p-6`}
    >
      <span
        className="tone-chip grid size-14 shrink-0 place-items-center rounded-full font-display text-2xl font-semibold"
        aria-hidden="true"
      >
        {p.name.slice(0, 1).toUpperCase()}
      </span>
      <span className="min-w-0 flex-1 truncate font-display text-2xl font-semibold tracking-tight text-slate-900">
        {p.name}
      </span>
      <ChevronRight
        className="size-5 text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-slate-700"
        aria-hidden="true"
      />
    </Link>
  )
}
