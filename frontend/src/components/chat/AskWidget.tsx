import {
  ArrowUp,
  Database,
  Globe,
  LoaderCircle,
  MessageCircle,
  Mic,
  Sparkles,
  Square,
  Trash2,
  X,
} from 'lucide-react'
import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { format, parseISO } from 'date-fns'
import { Navigate } from 'react-router'
import { postJson, type Guide, type MealWish, type SearchResult } from '../../api/client'
import {
  KEEP,
  loadHistory,
  saveHistory,
  setAskOpen,
  useAskOpen,
  useAskUnread,
  type AskMode,
  type Exchange,
} from '../../ask'
import { useFoodActions } from '../../food'
import MealCardForm from '../../forms/MealCardForm'
import { INSECURE_HELP, useVoice, voiceSupport } from '../../voice/useVoice'
import GuideView from './GuideView'
import Rate from './Rate'
import SearchAnswer from './SearchAnswer'
import StreamedAnswer, { type Answered } from './StreamedAnswer'

const MODES: {
  value: AskMode
  label: string
  icon: typeof Database
  hint: string
  placeholder: string
}[] = [
  {
    value: 'data',
    label: 'My data',
    icon: Database,
    hint: 'Answers from your calendar, reminders, money, food, notes and circles.',
    placeholder: 'Ask about your data…',
  },
  {
    value: 'web',
    label: 'Web',
    icon: Globe,
    hint: 'Sent to Perplexity, outside your home network.',
    placeholder: 'Search the web…',
  },
]

const SUGGESTIONS = [
  'What can you do?',
  'How much did I spend this month?',
  'What is on this week?',
  'Whose birthday is next?',
]

let counter = 0

/** Old links to the Ask page open the chat instead. */
export function AskRoute() {
  useEffect(() => setAskOpen(true), [])
  return <Navigate to="/" replace />
}

/**
 * "Ask Elsa" as a chat bubble in the bottom-right corner of every page, like a website's
 * help chat. Opens a panel (full screen on phones). The last five questions and answers
 * stay on this device until the chat is cleared.
 */
export default function AskWidget() {
  const open = useAskOpen()
  const unread = useAskUnread()
  const [exchanges, setExchanges] = useState<Exchange[]>(loadHistory)

  useEffect(() => saveHistory(exchanges), [exchanges])

  return (
    <>
      <button
        type="button"
        aria-label={open ? 'Close chat' : unread ? 'Ask Elsa, new answer' : 'Ask Elsa'}
        aria-expanded={open}
        onClick={() => setAskOpen(!open)}
        className={`fixed bottom-[calc(max(0.75rem,env(safe-area-inset-bottom))+5rem)] right-4 z-30 grid size-14 place-items-center rounded-full bg-sky-700 text-white shadow-[0_12px_28px_-8px] shadow-sky-900/60 ring-4 ring-white/30 transition hover:scale-105 hover:bg-sky-800 active:scale-95 md:bottom-6 md:right-6 ${
          open ? 'max-sm:hidden' : ''
        }`}
      >
        {open ? (
          <X className="size-6" aria-hidden="true" />
        ) : (
          <MessageCircle className="size-6" aria-hidden="true" />
        )}
        {unread && !open && (
          <span
            className="absolute right-0 top-0 size-4 rounded-full bg-rose-600 ring-2 ring-white"
            aria-hidden="true"
          />
        )}
      </button>
      {open && (
        <AskPanel
          exchanges={exchanges}
          setExchanges={setExchanges}
          onClose={() => setAskOpen(false)}
        />
      )}
    </>
  )
}

async function readMealWish(text: string): Promise<MealWish | null> {
  try {
    const wish = await postJson<MealWish | null>('/api/food/wish', { text })
    return wish && wish.date && wish.meal ? wish : null
  } catch {
    return null // an older Pi without Food: the question goes to Qwen as before
  }
}

/** "hi Elsa", "what can you do?", "expenses": the guide, read in code on the Pi (not Qwen). */
async function readGuide(text: string): Promise<Guide | null> {
  try {
    return await postJson<Guide | null>('/api/command/guide', { text })
  } catch {
    return null // an older Pi without the guide: the question goes to Qwen as before
  }
}

function MealCard({ wish, onDone }: { wish: MealWish; onDone: (answer: string) => void }) {
  const actions = useFoodActions()
  const day = format(parseISO(wish.date), 'EEEE d MMM')
  return (
    <div className="space-y-3 text-sm">
      <p className="font-medium">
        Change {wish.meal} on {day}?
      </p>
      {wish.new && (
        <p className="text-xs text-amber-800">
          “{wish.food}” is not in your foods yet; it will be added for {wish.meal}.
        </p>
      )}
      <MealCardForm
        draft={wish}
        onSave={async (m) => {
          await actions.setSlot.mutateAsync({ date: m.date, meal: m.meal, name: m.food })
          onDone(`Done: ${format(parseISO(m.date), 'EEEE d MMM')}, ${m.meal} is ${m.food}.`)
        }}
        onCancel={() => onDone('Okay, nothing changed.')}
      />
    </div>
  )
}

function AskPanel({
  exchanges,
  setExchanges,
  onClose,
}: {
  exchanges: Exchange[]
  setExchanges: (update: (now: Exchange[]) => Exchange[]) => void
  onClose: () => void
}) {
  const [mode, setMode] = useState<AskMode>('data')
  const [text, setText] = useState('')
  const name = useId()
  const scroller = useRef<HTMLDivElement>(null)
  const content = useRef<HTMLOListElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const current = MODES.find((m) => m.value === mode)!
  const maxLength = mode === 'data' ? 500 : 300
  const [support] = useState(voiceSupport)
  const [voiceNote, setVoiceNote] = useState<{ text: string; problem?: boolean } | null>(null)
  const voice = useVoice({
    // What Whistle heard is typed into the box, never sent: I read it, fix it, press Ask.
    onText: (heard) => {
      setText((now) => ((now.trim() ? `${now.trimEnd()} ` : '') + heard).slice(0, maxLength))
      setVoiceNote({ text: 'Check the text, correct it if needed, then press Ask.' })
      requestAnimationFrame(() => {
        const el = input.current
        el?.focus()
        el?.setSelectionRange(el.value.length, el.value.length)
      })
    },
    onError: (message) => setVoiceNote({ text: message, problem: true }),
  })

  function toggleVoice() {
    if (support === 'insecure') return setVoiceNote({ text: INSECURE_HELP, problem: true })
    if (voice.state === 'recording') return voice.stop()
    setVoiceNote(null)
    void voice.start()
  }

  // Keep the newest message in view, also while an answer is still being written.
  useEffect(() => {
    const el = scroller.current
    if (!el) return
    el.scrollTop = el.scrollHeight
    if (typeof ResizeObserver === 'undefined' || !content.current) return
    const ro = new ResizeObserver(() => (el.scrollTop = el.scrollHeight))
    ro.observe(content.current)
    return () => ro.disconnect()
  }, [exchanges.length])

  // Type straight away on a computer; on a phone, wait for a tap (no keyboard jumping up).
  useEffect(() => {
    if (window.matchMedia?.('(min-width: 640px)').matches) input.current?.focus()
  }, [])

  const finish = useCallback(
    (id: string, patch: Partial<Exchange>) =>
      setExchanges((now) =>
        now.some((x) => x.id === id && (x.answer !== undefined || x.web))
          ? now // already saved
          : now.map((x) => (x.id === id ? { ...x, ...patch } : x)),
      ),
    [setExchanges],
  )

  async function ask(question: string) {
    counter += 1
    const id = `ask-${Date.now()}-${counter}`
    setText('')
    setVoiceNote(null)
    // "fish and fries for lunch today" changes the food plan: a card to confirm, not Qwen
    // (Qwen can only answer). Read in code on the Pi, instantly; nothing is saved yet.
    const guide = mode === 'data' ? await readGuide(question) : null
    const meal = mode === 'data' && !guide ? await readMealWish(question) : null
    setExchanges((now) =>
      [
        ...now,
        { id, mode, text: question, ...(guide ? { guide } : {}), ...(meal ? { meal } : {}) },
      ].slice(-KEEP),
    )
  }

  function fill(sentence: string) {
    setText(sentence)
    requestAnimationFrame(() => {
      const el = input.current
      el?.focus()
      el?.setSelectionRange(sentence.length, sentence.length)
    })
  }

  function submit(ev: FormEvent) {
    ev.preventDefault()
    const question = text.trim()
    if (question) ask(question)
  }

  return (
    <div
      role="dialog"
      aria-label="Ask Elsa"
      onKeyDown={(e) => {
        if (e.key !== 'Escape') return
        if (voice.state === 'recording')
          voice.cancel() // Esc stops listening, keeps the chat
        else onClose()
      }}
      className="surface-strong fixed inset-0 z-40 flex flex-col overflow-hidden pb-[env(safe-area-inset-bottom)] sm:inset-auto sm:bottom-24 sm:right-6 sm:h-[min(40rem,calc(100dvh-8rem))] sm:w-[25rem] sm:rounded-[1.75rem] sm:pb-0 sm:shadow-2xl"
      style={{ animation: 'rise 0.22s ease-out both' }}
    >
      <header className="flex items-center gap-3 border-b border-slate-900/[0.06] px-4 pb-3 pt-[max(0.75rem,env(safe-area-inset-top))] sm:pt-4">
        <span className="grid size-10 shrink-0 place-items-center rounded-full bg-sky-500/15 text-sky-700">
          <Sparkles className="size-5" aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-[15px] font-semibold tracking-tight text-slate-900">Ask Elsa</h2>
          <p className="truncate text-xs text-slate-500">{current.hint}</p>
        </div>
        {exchanges.length > 0 && (
          <button
            type="button"
            aria-label="Clear chat"
            title="Clear chat"
            onClick={() => setExchanges(() => [])}
            className="grid size-9 shrink-0 place-items-center rounded-full text-slate-500 transition hover:bg-rose-50 hover:text-rose-700"
          >
            <Trash2 className="size-4" aria-hidden="true" />
          </button>
        )}
        <button
          type="button"
          aria-label="Close chat"
          onClick={onClose}
          className="grid size-9 shrink-0 place-items-center rounded-full text-slate-500 transition hover:bg-slate-900/5 hover:text-slate-900"
        >
          <X className="size-5" aria-hidden="true" />
        </button>
      </header>

      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
        {exchanges.length === 0 && (
          <div className="flex h-full flex-col items-center justify-center gap-4 text-center">
            <p className="text-sm text-slate-600">
              Ask anything about your days, money and people — or search the web.
            </p>
            <div className="flex flex-col items-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => {
                    setMode('data')
                    setText(s)
                    input.current?.focus()
                  }}
                  className="rounded-full border border-slate-900/10 bg-white/60 px-3.5 py-1.5 text-sm text-slate-700 transition hover:border-sky-500/40 hover:text-sky-800"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        <ol ref={content} aria-label="Messages" className="space-y-4 empty:hidden">
          {exchanges.map((x) => (
            <li key={x.id} className="space-y-2">
              <div className="flex justify-end">
                <p className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-sky-700 px-3.5 py-2 text-sm text-white shadow-sm">
                  {x.mode === 'web' && (
                    <>
                      <Globe
                        className="mr-1.5 inline size-3.5 align-[-2px] opacity-80"
                        aria-hidden="true"
                      />
                      <span className="sr-only">Web: </span>
                    </>
                  )}
                  {x.text}
                </p>
              </div>
              <div className="max-w-[92%] rounded-2xl rounded-bl-md bg-slate-900/[0.05] px-3.5 py-2.5 text-slate-900">
                {x.answer !== undefined ? (
                  <>
                    <p className="whitespace-pre-wrap text-sm">{x.answer}</p>
                    {x.rate && x.answerId && (
                      <Rate
                        commandId={x.answerId}
                        onRated={() =>
                          setExchanges((now) =>
                            now.map((e) => (e.id === x.id ? { ...e, rate: false } : e)),
                          )
                        }
                      />
                    )}
                  </>
                ) : x.guide ? (
                  <GuideView guide={x.guide} onAsk={(q) => void ask(q)} onFill={fill} />
                ) : x.meal ? (
                  <MealCard wish={x.meal} onDone={(answer) => finish(x.id, { answer })} />
                ) : x.mode === 'data' ? (
                  <StreamedAnswer
                    id={x.id}
                    question={x.text}
                    onDone={(answer: string, kept: Answered) => finish(x.id, { answer, ...kept })}
                  />
                ) : (
                  <SearchAnswer
                    id={x.id}
                    query={x.text}
                    saved={x.web}
                    onDone={(web: SearchResult) => finish(x.id, { web })}
                  />
                )}
              </div>
            </li>
          ))}
        </ol>
      </div>

      <form onSubmit={submit} className="border-t border-slate-900/[0.06] px-3 pb-3 pt-2.5">
        <fieldset className="mb-2 inline-flex gap-1 rounded-full bg-slate-900/[0.06] p-1">
          <legend className="sr-only">Ask about</legend>
          {MODES.map((m) => (
            <label
              key={m.value}
              className={`flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium transition has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-sky-500 ${
                mode === m.value
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <input
                type="radio"
                name={name}
                value={m.value}
                checked={mode === m.value}
                onChange={() => setMode(m.value)}
                className="sr-only"
              />
              <m.icon className="size-3.5" aria-hidden="true" />
              {m.label}
            </label>
          ))}
        </fieldset>
        {(voice.state === 'recording' || voice.state === 'working' || voiceNote) && (
          <p
            role="status"
            className={`mb-2 px-1 text-xs ${
              voice.state === 'idle' && voiceNote?.problem ? 'text-amber-800' : 'text-slate-600'
            }`}
          >
            {voice.state === 'recording'
              ? `Listening… ${voice.secondsLeft} s left. Tap the mic to stop, Esc to cancel.`
              : voice.state === 'working'
                ? 'Writing it down…'
                : voiceNote?.text}
          </p>
        )}
        <div className="flex items-center gap-2 rounded-2xl border border-slate-900/10 bg-white/70 py-1 pl-4 pr-1 transition focus-within:border-sky-500 focus-within:ring-4 focus-within:ring-sky-500/15">
          <input
            ref={input}
            aria-label={mode === 'data' ? 'Question' : 'Web search'}
            value={text}
            maxLength={maxLength}
            onChange={(e) => {
              setText(e.target.value)
              if (voiceNote && !voiceNote.problem) setVoiceNote(null)
            }}
            placeholder={current.placeholder}
            className="min-w-0 flex-1 bg-transparent py-2 text-[15px] text-slate-900 placeholder:text-slate-400 focus:outline-none"
          />
          {support !== 'none' && (
            <button
              type="button"
              onClick={toggleVoice}
              disabled={voice.state === 'starting' || voice.state === 'working'}
              aria-label={
                voice.state === 'recording'
                  ? 'Stop recording'
                  : voice.state === 'working'
                    ? 'Writing it down'
                    : 'Speak'
              }
              title={voice.state === 'recording' ? 'Stop recording' : 'Speak instead of typing'}
              className={`relative grid size-10 shrink-0 place-items-center rounded-xl transition disabled:opacity-60 ${
                voice.state === 'recording'
                  ? 'bg-rose-600 text-white hover:bg-rose-700'
                  : 'text-slate-500 hover:bg-slate-900/5 hover:text-slate-900'
              }`}
            >
              {voice.state === 'recording' ? (
                <>
                  <span
                    className="absolute inset-0 animate-ping rounded-xl bg-rose-500/30 motion-reduce:hidden"
                    aria-hidden="true"
                  />
                  <Square className="relative size-4 fill-current" aria-hidden="true" />
                </>
              ) : voice.state === 'working' || voice.state === 'starting' ? (
                <LoaderCircle className="size-5 animate-spin" aria-hidden="true" />
              ) : (
                <Mic className="size-5" aria-hidden="true" />
              )}
            </button>
          )}
          <button
            type="submit"
            aria-label={mode === 'data' ? 'Ask' : 'Search'}
            disabled={!text.trim()}
            className="grid size-10 shrink-0 place-items-center rounded-xl bg-sky-700 text-white transition hover:bg-sky-800 disabled:opacity-35"
          >
            <ArrowUp className="size-5" aria-hidden="true" />
          </button>
        </div>
      </form>
    </div>
  )
}
