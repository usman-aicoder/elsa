import { format, parseISO } from 'date-fns'
import { ArrowUpRight, Clock, Coffee, Newspaper, Radio } from 'lucide-react'
import { useEffect } from 'react'
import { useLocation } from 'react-router'
import PageHeader from '../components/PageHeader'
import { Motto, StatRow } from '../components/ui/StatTile'
import { useDashboard } from '../hooks/useDashboard'

/** Every headline with its summary. The ticker links here, to the story that was tapped. */
export default function NewsPage() {
  const news = useDashboard().data?.news
  const { hash } = useLocation()
  const items = news?.items ?? []

  useEffect(() => {
    if (!hash || items.length === 0) return
    const el = document.getElementById(hash.slice(1))
    el?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
    el?.focus({ preventScroll: true })
  }, [hash, items.length])

  return (
    <main className="mx-auto max-w-3xl">
      <PageHeader
        title="News"
        tagline={['Read', 'Learn', 'Reflect']}
        subtitle={
          news
            ? `Updated ${format(parseISO(news.fetched_at), 'HH:mm')}${news.stale ? ' · could not update lately' : ''}`
            : undefined
        }
      />
      {news && (
        <StatRow
          stats={[
            {
              label: 'Headlines',
              value: items.length,
              icon: Newspaper,
              foot: 'fetched every hour',
            },
            {
              label: 'Sources',
              value: new Set(items.map((n) => n.source)).size,
              icon: Radio,
              foot: 'chosen in Settings',
            },
            {
              label: 'Updated',
              value: format(parseISO(news.fetched_at), 'HH:mm'),
              icon: Clock,
              foot: news.stale ? 'could not update lately' : 'up to date',
            },
          ]}
        />
      )}
      {items.length === 0 ? (
        <p className="surface rounded-[1.75rem] p-6 text-slate-600">
          No headlines yet; they are fetched every hour.
        </p>
      ) : (
        <ol className="space-y-3">
          {items.map((n, i) => {
            const target = hash === `#n${i}`
            return (
              <li
                key={n.link}
                id={`n${i}`}
                tabIndex={-1}
                className={`surface rounded-[1.75rem] p-5 outline-none transition sm:p-6 ${
                  target ? 'ring-2 ring-sky-500' : ''
                }`}
              >
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-sky-700">
                  {n.source}
                  {n.published && (
                    <span className="font-normal normal-case tracking-normal text-slate-500">
                      {' '}
                      · {format(parseISO(n.published), 'EEE d MMM, HH:mm')}
                    </span>
                  )}
                </p>
                <h2 className="mt-1.5 text-lg font-semibold leading-snug tracking-tight text-slate-900">
                  {n.title}
                </h2>
                {n.summary && <p className="mt-2 text-slate-700">{n.summary}</p>}
                <a
                  href={n.link}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-sky-700 hover:underline"
                >
                  Read the full story
                  <span className="sr-only"> (opens {n.source} in a new tab)</span>
                  <ArrowUpRight className="size-4" aria-hidden="true" />
                </a>
              </li>
            )
          })}
        </ol>
      )}
      <Motto icon={Coffee}>Stay informed, not overwhelmed.</Motto>
    </main>
  )
}
