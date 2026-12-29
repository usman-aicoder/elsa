import { Newspaper } from 'lucide-react'
import type { News } from '../api/client'
import NewsList from './NewsList'
import Tile, { Empty } from './Tile'

const SHOWN = 5

export default function NewsTile({ news }: { news: News | null }) {
  const badge = news?.stale ? (
    <span className="rounded bg-amber-50 px-2 py-0.5 text-xs text-amber-800">not updated</span>
  ) : undefined
  return (
    <Tile title="News" icon={Newspaper} badge={badge}>
      {news && news.items.length > 0 ? (
        <NewsList items={news.items.slice(0, SHOWN)} />
      ) : (
        <Empty>No headlines yet; they are fetched every hour.</Empty>
      )}
    </Tile>
  )
}
