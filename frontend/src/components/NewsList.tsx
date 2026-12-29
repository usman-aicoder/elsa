import type { NewsItem } from '../api/client'

export default function NewsList({ items }: { items: NewsItem[] }) {
  return (
    <ul className="space-y-2 text-sm">
      {items.map((n) => (
        <li key={n.link}>
          <a
            href={n.link}
            target="_blank"
            rel="noopener noreferrer"
            className="font-medium text-slate-900 hover:text-sky-800 hover:underline"
          >
            {n.title}
          </a>
          {n.summary && <p className="text-slate-600">{n.summary}</p>}
          <p className="text-xs text-slate-400">{n.source}</p>
        </li>
      ))}
    </ul>
  )
}
