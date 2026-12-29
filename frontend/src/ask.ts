import { useSyncExternalStore } from 'react'
import type { Guide, MealWish, SearchResult } from './api/client'

/** The floating "Ask Elsa" chat: whether it is open, and the last few exchanges. */

export type AskMode = 'data' | 'web'
export type Exchange = {
  answerId?: string // kept on the Pi for training; with `rate`, a 👍/👎 is asked
  rate?: boolean
  id: string
  mode: AskMode
  text: string
  answer?: string // Qwen's finished answer
  web?: SearchResult // Perplexity's finished answer
  meal?: MealWish // a change to the food plan, shown as a card until saved or cancelled
  guide?: Guide // "hi Elsa", "expenses": what Elsa can do, read in code
}

/** How many exchanges are kept on this device until the chat is cleared. */
export const KEEP = 5
const STORE_KEY = 'elsa-ask'

export function loadHistory(): Exchange[] {
  try {
    const saved = JSON.parse(localStorage.getItem(STORE_KEY) ?? '[]')
    return Array.isArray(saved) ? saved.slice(-KEEP) : []
  } catch {
    return []
  }
}

/** Only finished answers are kept; one still being written is not worth saving. */
export function saveHistory(list: Exchange[]) {
  const finished = list.filter((x) => x.answer !== undefined || x.web).slice(-KEEP)
  try {
    if (finished.length) localStorage.setItem(STORE_KEY, JSON.stringify(finished))
    else localStorage.removeItem(STORE_KEY)
  } catch {
    // storage full or blocked: the chat still works, it just is not remembered
  }
}

let open = false
let unread = false // an answer arrived while the chat was closed: a red dot on the bubble
const listeners = new Set<() => void>()

export function setAskOpen(value: boolean) {
  open = value
  if (open) unread = false
  listeners.forEach((l) => l())
}

/** Call when an answer has finished (or failed). Shows the red dot if the chat is closed. */
export function answerReady() {
  if (open) return
  unread = true
  listeners.forEach((l) => l())
}

export function useAskOpen(): boolean {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l)
      return () => listeners.delete(l)
    },
    () => open,
  )
}

export function useAskUnread(): boolean {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l)
      return () => listeners.delete(l)
    },
    () => unread,
  )
}
