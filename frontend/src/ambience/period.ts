import { useSyncExternalStore } from 'react'

/** The four looks of the day. Night is also when "Auto" turns dark mode on. */
export type Period = 'morning' | 'noon' | 'afternoon' | 'night'

export const PERIODS: { id: Period; label: string; hours: string }[] = [
  { id: 'morning', label: 'Morning', hours: '06–10' },
  { id: 'noon', label: 'Midday', hours: '10–16' },
  { id: 'afternoon', label: 'Afternoon', hours: '16–22' },
  { id: 'night', label: 'Night', hours: '22–06' },
]

export function periodAt(d: Date): Period {
  const h = d.getHours()
  if (h >= 6 && h < 10) return 'morning'
  if (h >= 10 && h < 16) return 'noon'
  if (h >= 16 && h < 22) return 'afternoon'
  return 'night'
}

export function greeting(d: Date): string {
  const h = d.getHours()
  if (h >= 5 && h < 12) return 'Good morning'
  if (h >= 12 && h < 18) return 'Good afternoon'
  return 'Good evening'
}

// One shared clock for the whole app: checks every 30 s and tells subscribers when the
// period changes. A preview (Settings → "See it at…") overrides it until cleared.
const listeners = new Set<() => void>()
let current: Period = periodAt(new Date())
let preview: Period | null = null
let timer: ReturnType<typeof setInterval> | undefined

function notify() {
  listeners.forEach((l) => l())
}

function tick() {
  const now = periodAt(new Date())
  if (now !== current) {
    current = now
    notify()
  }
}

export function getPeriod(): Period {
  return preview ?? current
}

export function getPreview(): Period | null {
  return preview
}

export function setPreview(p: Period | null) {
  preview = p
  notify()
}

export function subscribePeriod(l: () => void) {
  listeners.add(l)
  timer ??= setInterval(tick, 30_000)
  return () => {
    listeners.delete(l)
    if (listeners.size === 0 && timer) {
      clearInterval(timer)
      timer = undefined
    }
  }
}

export function usePeriod(): Period {
  return useSyncExternalStore(subscribePeriod, getPeriod)
}

export function usePreview(): Period | null {
  return useSyncExternalStore(subscribePeriod, getPreview)
}
