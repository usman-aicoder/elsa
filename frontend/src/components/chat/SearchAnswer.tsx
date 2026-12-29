import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { postJson, type SearchResult } from '../../api/client'
import { answerReady } from '../../ask'

type Props = {
  id: string
  query: string
  saved?: SearchResult // an earlier answer: shown as it was, not searched again
  onDone?: (result: SearchResult) => void
}

/** A Perplexity answer with its sources. Only mounted after the query was confirmed. */
export default function SearchAnswer({ id, query, saved, onDone }: Props) {
  const search = useQuery({
    queryKey: ['search', id, query],
    queryFn: () => postJson<SearchResult>('/api/search', { query }).finally(answerReady),
    initialData: saved,
    staleTime: Infinity,
    retry: false,
  })
  useEffect(() => {
    if (search.data && !saved) onDone?.(search.data)
  }, [search.data, saved, onDone])

  if (search.isPending) return <p className="text-sm text-slate-500">Searching the web…</p>
  if (search.isError) {
    return (
      <p role="alert" className="text-sm text-rose-700">
        {search.error.message}
      </p>
    )
  }
  return <SearchResultView result={search.data} />
}

export function SearchResultView({ result: { answer, sources } }: { result: SearchResult }) {
  return (
    <div className="text-sm">
      <p className="whitespace-pre-wrap">{answer}</p>
      {sources.length > 0 && (
        <ol className="mt-2 list-inside list-decimal space-y-0.5 text-slate-600">
          {sources.map((s) => (
            <li key={s.url} className="truncate">
              <a
                href={s.url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-sky-700 underline hover:text-sky-900"
              >
                {s.title}
              </a>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
