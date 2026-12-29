import {
  ArrowUp,
  BellPlus,
  CalendarPlus,
  CircleHelp,
  Receipt,
  Sparkles,
  StickyNote,
} from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import type { CommandItem, CommandResponse } from '../../api/client'
import { useCancelCommand, useConfirmCommand, useSendCommand } from '../../hooks/useCommand'
import { usePreferences } from '../../hooks/useData'
import { useToday } from '../../hooks/useToday'
import CommandCard from './CommandCard'
import Rate from './Rate'
import ResultView from './ResultView'
import TraceView from './TraceView'

type Shown = CommandItem | { type: 'cancelled' }
type Exchange = {
  id: string
  text: string
  items: Shown[]
  trace: CommandResponse['trace']
  latencyMs: number
  rate?: boolean // a 👍/👎 for an answer to a new question (kept for training later)
  note?: string | null // e.g. the frontier model could not be reached: Elsa's rules answered
}

const KEEP = 5

/** One tap starts the sentence; the user finishes it. */
const STARTERS = [
  { label: 'Event', icon: CalendarPlus, text: 'Add an event ' },
  { label: 'Reminder', icon: BellPlus, text: 'Remind me to ' },
  { label: 'Expense', icon: Receipt, text: 'I spent ' },
  { label: 'Note', icon: StickyNote, text: 'Note: ' },
]

export default function ChatPanel({ className = '' }: { className?: string }) {
  const [text, setText] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const [history, setHistory] = useState<Exchange[]>([])
  const send = useSendCommand()
  const confirm = useConfirmCommand()
  const cancel = useCancelCommand()
  const { today, currency } = useToday()
  const categories = usePreferences().data?.expense_categories ?? []

  const replace = (id: string, index: number, item: Shown) =>
    setHistory((h) =>
      h.map((ex) =>
        ex.id === id ? { ...ex, items: ex.items.map((it, i) => (i === index ? item : it)) } : ex,
      ),
    )

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    if (await ask(text.trim())) setText('')
  }

  /** Sends a sentence (typed, or from a guide button); true when it was answered. */
  async function ask(sentence: string) {
    if (!sentence || send.isPending) return false
    const r: CommandResponse | null = await send.mutateAsync(sentence).catch(() => null)
    if (!r) return false // the error is shown under the box
    const exchange = {
      id: r.id,
      text: r.text,
      items: r.items,
      trace: r.trace,
      latencyMs: r.latency_ms,
      rate: r.rate,
      note: r.note,
    }
    setHistory((h) => [exchange, ...h].slice(0, KEEP))
    return true
  }

  function start(starter: string) {
    setText(starter)
    requestAnimationFrame(() => {
      const el = input.current
      el?.focus()
      el?.setSelectionRange(starter.length, starter.length)
    })
  }

  return (
    <section
      aria-label="Ask Elsa"
      className={`surface @container min-w-0 rounded-[1.75rem] p-3 sm:p-4 ${className}`}
    >
      <form onSubmit={submit} className="flex items-center gap-2">
        <Sparkles className="ml-2 size-5 shrink-0 text-sky-600" aria-hidden="true" />
        <input
          ref={input}
          aria-label="Command"
          value={text}
          maxLength={300}
          onChange={(e) => setText(e.target.value)}
          placeholder="Ask or tell Elsa… e.g. dentist tomorrow at 9"
          className="min-w-0 flex-1 bg-transparent px-1 py-2.5 text-base text-slate-900 placeholder:text-slate-500 focus:outline-none"
        />
        <button
          type="submit"
          aria-label="Send"
          disabled={send.isPending || !text.trim()}
          className="flex h-11 shrink-0 items-center gap-1.5 rounded-full bg-sky-700 px-4 text-sm font-medium text-white shadow-sm transition hover:bg-sky-800 disabled:opacity-40"
        >
          {send.isPending ? (
            'Thinking…'
          ) : (
            <>
              <span className="hidden sm:inline">Send</span>
              <ArrowUp className="size-4" aria-hidden="true" />
            </>
          )}
        </button>
      </form>
      <div className="mt-2 flex gap-2 overflow-x-auto px-1 pb-1 [scrollbar-width:none]">
        {STARTERS.map(({ label, icon: Icon, text: starter }) => (
          <button
            key={label}
            type="button"
            onClick={() => start(starter)}
            className="flex shrink-0 items-center gap-1.5 rounded-full border border-slate-900/10 bg-white/50 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-sky-500/40 hover:bg-white/80 hover:text-sky-800"
          >
            <Icon className="size-3.5" aria-hidden="true" />
            {label}
          </button>
        ))}
        <button
          type="button"
          onClick={() => ask('What can you do?')}
          className="flex shrink-0 items-center gap-1.5 rounded-full border border-slate-900/10 bg-white/50 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-sky-500/40 hover:bg-white/80 hover:text-sky-800"
        >
          <CircleHelp className="size-3.5" aria-hidden="true" />
          What can you do?
        </button>
      </div>
      {send.isError && (
        <p role="alert" className="mt-2 px-2 text-sm text-rose-700">
          {send.error.message}
        </p>
      )}

      <ol className="space-y-3 empty:hidden [&:not(:empty)]:mt-3 [&:not(:empty)]:border-t [&:not(:empty)]:border-slate-900/5 [&:not(:empty)]:px-2 [&:not(:empty)]:pt-3">
        {history.map((ex) => (
          <li key={ex.id} className="space-y-2">
            <p className="text-sm text-slate-500">“{ex.text}”</p>
            {ex.note && <p className="text-xs text-amber-800">⚠ {ex.note}</p>}
            {ex.items.map((item, i) => (
              <div key={i}>
                {item.type === 'refusal' && <p className="text-sm">{item.message}</p>}
                {item.type === 'saved' && (
                  <p className="text-sm text-emerald-800">✓ {item.message}</p>
                )}
                {item.type === 'cancelled' && (
                  <p className="text-sm text-slate-500">Cancelled — nothing was saved.</p>
                )}
                {item.type === 'result' && (
                  <ResultView
                    id={`${ex.id}-${i}`}
                    result={item}
                    onAsk={ask}
                    onFill={start}
                    commandId={ex.id}
                  />
                )}
                {item.type === 'card' && (
                  <CommandCard
                    card={item}
                    today={today}
                    currency={currency}
                    categories={categories}
                    onConfirm={async (body) => {
                      const out = await confirm.mutateAsync({ ...body, command_id: ex.id })
                      replace(ex.id, i, out)
                    }}
                    onCancel={() => {
                      cancel.mutate({ command_id: ex.id, tool: item.tool })
                      replace(ex.id, i, { type: 'cancelled' })
                    }}
                  />
                )}
              </div>
            ))}
            {ex.rate && <Rate key={`rate-${ex.id}`} commandId={ex.id} />}
            {ex.trace && <TraceView trace={ex.trace} latencyMs={ex.latencyMs} />}
          </li>
        ))}
      </ol>
    </section>
  )
}
