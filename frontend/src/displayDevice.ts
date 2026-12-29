import { useEffect, useSyncExternalStore } from 'react'
import { useLocation, useNavigate } from 'react-router'

/** "This device is a home display" is per device (the tablet on its stand, not the phone). */
const KEY = 'elsa-display-device'
const listeners = new Set<() => void>()

export function isDisplayDevice(): boolean {
  return localStorage.getItem(KEY) === '1'
}

export function setDisplayDevice(on: boolean) {
  if (on) localStorage.setItem(KEY, '1')
  else localStorage.removeItem(KEY)
  listeners.forEach((l) => l())
}

export function useDisplayDevice(): boolean {
  return useSyncExternalStore((l) => {
    listeners.add(l)
    return () => listeners.delete(l)
  }, isDisplayDevice)
}

const ACTIVITY = ['pointerdown', 'keydown', 'wheel', 'touchstart', 'scroll'] as const

/** On a display device, go back to the display after `minutes` without a touch. */
export function useReturnToDisplay(minutes: number, blocked: boolean) {
  const on = useDisplayDevice()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const active = on && !blocked && pathname !== '/display' && pathname !== '/welcome'

  useEffect(() => {
    if (!active) return
    let timer: ReturnType<typeof setTimeout>
    const restart = () => {
      clearTimeout(timer)
      timer = setTimeout(() => {
        // Not while a popup or a half-typed form is open
        if (document.querySelector('dialog[open]')) return restart()
        navigate('/display')
      }, minutes * 60_000)
    }
    restart()
    ACTIVITY.forEach((e) => window.addEventListener(e, restart, { passive: true, capture: true }))
    return () => {
      clearTimeout(timer)
      ACTIVITY.forEach((e) => window.removeEventListener(e, restart, { capture: true }))
    }
  }, [active, minutes, navigate])
}
