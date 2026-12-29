import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { del, getJson, putJson, type Appearance, type Wallpaper } from './api/client'

/** Matches backend/app/services/appearance.py (used until the Pi answers). */
export const DEFAULT_APPEARANCE: Appearance = {
  name: '',
  wallpaper: 'scene:hills',
  wallpaper_daily: false,
  accent: 'ocean',
  cards: 'glass',
  clock_24h: true,
  ticker: true,
  ticker_speed: 'normal',
  dates_banner_days: 7,
  display_idle_minutes: 3,
  tiles: [
    { id: 'briefing', place: 'home' },
    { id: 'week', place: 'home' },
    { id: 'dinner', place: 'home' },
    { id: 'reminders', place: 'home' },
    { id: 'news', place: 'more' },
    { id: 'mail', place: 'more' },
    { id: 'system', place: 'more' },
    { id: 'money', place: 'hidden' }, // spending lives on the Expenses tab
  ],
  tiles_version: 2,
}

const KEY = ['appearance']
const CACHE = 'elsa-appearance' // the last settings seen, so the next load does not flash

function cached(): Appearance {
  try {
    return { ...DEFAULT_APPEARANCE, ...JSON.parse(localStorage.getItem(CACHE) ?? '{}') }
  } catch {
    return DEFAULT_APPEARANCE
  }
}

function remember(a: Appearance) {
  try {
    localStorage.setItem(CACHE, JSON.stringify(a))
  } catch {
    // private mode or full: the page still works, it may just flash on the next load
  }
}

export function useAppearance(): Appearance {
  const q = useQuery({
    queryKey: KEY,
    queryFn: async () => {
      const a = await getJson<Appearance>('/api/appearance')
      remember(a)
      return a
    },
    initialData: cached,
    initialDataUpdatedAt: 0, // always ask the Pi once
    staleTime: 60_000,
    refetchInterval: 5 * 60_000, // a change made on the phone reaches the tablet
    retry: 1,
  })
  return q.data
}

/** Saves at once and shows the change before the Pi has answered. */
export function useSaveAppearance() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (a: Appearance) => putJson<Appearance>('/api/appearance', a),
    onMutate: async (a) => {
      await qc.cancelQueries({ queryKey: KEY })
      const before = qc.getQueryData<Appearance>(KEY)
      qc.setQueryData(KEY, a)
      return { before }
    },
    onError: (_e, _a, ctx) => {
      if (ctx?.before) qc.setQueryData(KEY, ctx.before)
    },
    onSuccess: (saved) => {
      qc.setQueryData(KEY, saved)
      remember(saved)
    },
  })
}

/** Accent and card style live on <html> so every page (and index.html) can use them. */
export function useApplyAppearance(a: Appearance) {
  useEffect(() => {
    const root = document.documentElement
    if (a.accent === 'ocean') delete root.dataset.accent
    else root.dataset.accent = a.accent
    root.dataset.cards = a.cards
  }, [a.accent, a.cards])
}

const WALLPAPERS = ['wallpapers']

export function useWallpapers() {
  return useQuery({
    queryKey: WALLPAPERS,
    queryFn: () => getJson<Wallpaper[]>('/api/wallpapers'),
    retry: 1,
  })
}

export function useUploadWallpaper() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (file: File) => {
      const resp = await fetch('/api/wallpapers', {
        method: 'POST',
        headers: { 'Content-Type': file.type || 'application/octet-stream' },
        body: file,
      })
      if (!resp.ok) {
        const detail = await resp.json().catch(() => ({}))
        throw new Error(
          typeof detail.detail === 'string' ? detail.detail : `Upload failed (${resp.status})`,
        )
      }
      return (await resp.json()) as Wallpaper
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: WALLPAPERS }),
  })
}

export function useRemoveWallpaper() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (name: string) => del(`/api/wallpapers/${name}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: WALLPAPERS })
      qc.invalidateQueries({ queryKey: KEY })
    },
  })
}
