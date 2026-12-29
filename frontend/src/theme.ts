import { useSyncExternalStore } from 'react'
import { getPeriod, subscribePeriod } from './ambience/period'

/** Light, dark, or Auto: dark at night (22–06), light the rest of the day.
 *  Kept in this browser only, so the tablet on its stand can differ from a phone. */
export type ThemeChoice = 'system' | 'light' | 'dark'

export const THEME_KEY = 'elsa-theme'
const listeners = new Set<() => void>()

export function getChoice(): ThemeChoice {
  const v = localStorage.getItem(THEME_KEY)
  return v === 'light' || v === 'dark' ? v : 'system'
}

export function isDark(choice: ThemeChoice = getChoice()): boolean {
  return choice === 'dark' || (choice === 'system' && getPeriod() === 'night')
}

/** Puts .dark on <html>. index.html does the same before the first paint (no white flash). */
export function applyTheme() {
  document.documentElement.classList.toggle('dark', isDark())
  listeners.forEach((l) => l())
}

export function setChoice(choice: ThemeChoice) {
  if (choice === 'system') localStorage.removeItem(THEME_KEY)
  else localStorage.setItem(THEME_KEY, choice)
  applyTheme()
}

/** Re-check when the time of day changes (or is previewed). Call once at startup. */
export function watchTimeOfDay() {
  subscribePeriod(applyTheme)
}

function subscribe(l: () => void) {
  listeners.add(l)
  return () => listeners.delete(l)
}

export function useTheme(): { choice: ThemeChoice; dark: boolean } {
  const choice = useSyncExternalStore(subscribe, getChoice)
  const dark = useSyncExternalStore(subscribe, () => isDark(choice))
  return { choice, dark }
}
