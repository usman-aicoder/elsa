import { useSyncExternalStore } from 'react'
import { answerReady } from '../ask'
import { streamText } from './client'

export type StreamState = {
  text: string
  status: 'streaming' | 'done' | 'error'
  error?: string
  answerId?: string // a question asked directly: kept on the Pi for training, can be rated
  rate?: boolean // a 👍/👎 is asked (a question not rated before)
}

// Answers live outside React so a stream starts exactly once per key (StrictMode mounts
// effects twice in development) and keeps going if its component scrolls away or the chat
// is closed: the answer is there when it is opened again.
const states = new Map<string, StreamState>()
const listeners = new Set<() => void>()

function set(key: string, state: StreamState) {
  states.set(key, state)
  listeners.forEach((l) => l())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Ask Qwen; does nothing if this key already has an answer (or one on the way).
 * `commandId`: the command this question came from, so the Pi keeps the answer with it. */
export function startChat(key: string, question: string, commandId?: string) {
  if (states.has(key)) return
  set(key, { text: '', status: 'streaming' })
  streamText(
    '/api/chat',
    commandId ? { question, command_id: commandId } : { question },
    (piece) => {
      const s = states.get(key)!
      set(key, { ...s, text: s.text + piece })
    },
    (headers) => {
      const answerId = headers.get('X-Answer-Id') ?? undefined
      if (answerId) set(key, { ...states.get(key)!, answerId, rate: headers.get('X-Rate') === '1' })
    },
  )
    .then(() => set(key, { ...states.get(key)!, status: 'done' }))
    .catch((e: Error) => set(key, { ...states.get(key)!, status: 'error', error: e.message }))
    .finally(answerReady)
}

export function useStream(key: string): StreamState | undefined {
  return useSyncExternalStore(subscribe, () => states.get(key))
}

/** For tests. */
export function resetStreams() {
  states.clear()
}
