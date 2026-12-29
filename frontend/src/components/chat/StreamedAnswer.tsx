import { useEffect } from 'react'
import { startChat, useStream } from '../../api/streams'

export type Answered = { answerId?: string; rate?: boolean }
type Props = {
  id: string
  question: string
  commandId?: string
  onDone?: (answer: string, kept: Answered) => void
}

/** Qwen's answer to a question about my own data, appearing as it is written. */
export default function StreamedAnswer({ id, question, commandId, onDone }: Props) {
  useEffect(() => startChat(id, question, commandId), [id, question, commandId])
  const s = useStream(id)
  const done = s?.status === 'done' ? s.text : undefined
  const answerId = s?.answerId
  const rate = s?.rate
  useEffect(() => {
    if (done !== undefined) onDone?.(done, { answerId, rate })
  }, [done, onDone, answerId, rate])

  return (
    <div className="text-sm" aria-live="polite" aria-busy={s?.status === 'streaming'}>
      {s?.text ? (
        <p className="whitespace-pre-wrap">
          {s.text}
          {s.status === 'streaming' && <span className="animate-pulse text-slate-400"> ▍</span>}
        </p>
      ) : (
        s?.status !== 'error' && (
          <>
            <p className="text-slate-500">Elsa is thinking…</p>
            <p className="mt-1 text-xs text-slate-500">
              This can take a minute. You can close the chat: a red dot on the chat button shows
              when the answer is ready.
            </p>
          </>
        )
      )}
      {s?.status === 'error' && (
        <p role="alert" className="text-rose-700">
          {s.error}
        </p>
      )}
    </div>
  )
}
