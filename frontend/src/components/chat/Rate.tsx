import { ThumbsDown, ThumbsUp } from 'lucide-react'
import { useState } from 'react'
import { postJson } from '../../api/client'

/** "Was this right? 👍 👎" under an answer to a new question. The rating is kept on the Pi with
 * the question and answer, for teaching a local model later; nothing is sent anywhere. */
export default function Rate({ commandId, onRated }: { commandId: string; onRated?: () => void }) {
  const [state, setState] = useState<'ask' | 'sending' | 'done' | 'error'>('ask')

  async function send(good: boolean) {
    setState('sending')
    try {
      await postJson(`/api/command/${commandId}/rating`, { good })
      setState('done')
      onRated?.()
    } catch {
      setState('error')
    }
  }

  if (state === 'done')
    return <p className="mt-2 text-xs text-slate-500">Thanks, noted for teaching Elsa.</p>
  const button =
    'grid size-8 place-items-center rounded-full border border-slate-900/10 bg-white/60 text-slate-600 transition hover:border-sky-500/40 hover:text-sky-800 disabled:opacity-40'
  return (
    <div role="group" aria-label="Rate this answer" className="mt-2 flex items-center gap-2">
      <span className="text-xs text-slate-500">
        {state === 'error' ? 'That did not work. Try again?' : 'Was this right?'}
      </span>
      <button
        type="button"
        aria-label="Good answer"
        className={button}
        disabled={state === 'sending'}
        onClick={() => send(true)}
      >
        <ThumbsUp className="size-4" aria-hidden="true" />
      </button>
      <button
        type="button"
        aria-label="Wrong answer"
        className={button}
        disabled={state === 'sending'}
        onClick={() => send(false)}
      >
        <ThumbsDown className="size-4" aria-hidden="true" />
      </button>
    </div>
  )
}
