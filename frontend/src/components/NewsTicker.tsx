import { Pause, Play } from 'lucide-react'
import { useState, type CSSProperties } from 'react'
import { Link } from 'react-router'
import type { News } from '../api/client'

const SECONDS_PER_HEADLINE = { slow: 14, normal: 9, fast: 6 }

type Props = { news: News | null | undefined; speed: keyof typeof SECONDS_PER_HEADLINE }

/**
 * Headlines running along the top like a TV news bar. A headline opens the News page at
 * that story. It stops while the pointer or keyboard focus is on it, and has a pause button
 * (moving content must be stoppable). With reduced motion it does not move: it scrolls.
 */
export default function NewsTicker({ news, speed }: Props) {
  const [paused, setPaused] = useState(false)
  const items = news?.items ?? []
  if (items.length === 0) return null

  const list = (copy: boolean) => (
    <ul className="flex shrink-0 items-center" aria-hidden={copy || undefined}>
      {items.map((item, i) => (
        <li key={i} className="flex items-center">
          <Link
            to={{ pathname: '/news', hash: `#n${i}` }}
            tabIndex={copy ? -1 : undefined}
            className="whitespace-nowrap rounded px-1 text-[13px] font-medium text-slate-800 hover:text-sky-700 hover:underline"
          >
            {item.title}
          </Link>
          <span aria-hidden="true" className="mx-4 size-1 rounded-full bg-sky-500" />
        </li>
      ))}
    </ul>
  )

  return (
    <section
      aria-label="Headlines"
      className="surface-strong flex h-10 items-center overflow-hidden border-x-0 border-t-0"
    >
      <Link
        to="/news"
        className="z-10 flex h-full shrink-0 items-center gap-2 bg-sky-700 px-3 text-[11px] font-semibold uppercase tracking-[0.14em] text-white sm:px-4"
      >
        <span className="size-1.5 animate-pulse rounded-full bg-white" aria-hidden="true" />
        News
      </Link>
      <div
        className="group relative flex h-full min-w-0 flex-1 items-center overflow-hidden motion-reduce:overflow-x-auto"
        style={{
          maskImage:
            'linear-gradient(90deg, transparent, black 24px, black calc(100% - 24px), transparent)',
        }}
      >
        <div
          className="flex w-max [animation:ticker_var(--ticker-s)_linear_infinite] group-focus-within:[animation-play-state:paused] group-hover:[animation-play-state:paused] motion-reduce:!animate-none"
          style={
            {
              '--ticker-s': `${items.length * SECONDS_PER_HEADLINE[speed]}s`,
              // inline, so it wins over the running animation
              animationPlayState: paused ? 'paused' : undefined,
            } as CSSProperties
          }
        >
          {list(false)}
          <div className="motion-reduce:hidden">{list(true)}</div>
        </div>
      </div>
      <button
        type="button"
        onClick={() => setPaused((p) => !p)}
        aria-pressed={paused}
        aria-label={paused ? 'Play headlines' : 'Pause headlines'}
        className="grid h-full w-10 shrink-0 place-items-center text-slate-600 hover:text-slate-900 motion-reduce:hidden"
      >
        {paused ? (
          <Play className="size-4" aria-hidden="true" />
        ) : (
          <Pause className="size-4" aria-hidden="true" />
        )}
      </button>
    </section>
  )
}
