/**
 * Built-in wallpapers (data; drawn by SceneArt.tsx): layered landscapes drawn in code, so they work offline, stay sharp on
 * any screen and recolour themselves for each time of day. Every layer is the scene's land
 * colour, lit for the period, then faded towards the sky's haze the further back it is
 * (atmospheric perspective). Shapes come from a seeded random generator: the same every time.
 */
import type { Period } from './period'

export type SceneId = 'hills' | 'mountains' | 'valley' | 'lake' | 'coast' | 'forest' | 'dunes'

export const W = 1600
export const H = 1000

// ---- colour ------------------------------------------------------------------------------

function rgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

export function mix(a: string, b: string, t: number): string {
  const [r1, g1, b1] = rgb(a)
  const [r2, g2, b2] = rgb(b)
  const c = (x: number, y: number) =>
    Math.round(x + (y - x) * t)
      .toString(16)
      .padStart(2, '0')
  return `#${c(r1, r2)}${c(g1, g2)}${c(b1, b2)}`
}

// ---- skies -------------------------------------------------------------------------------

export type Sky = {
  top: string
  mid: string
  horizon: string
  haze: string // what distant land fades into
  light: string // colour of the light falling on the land
  lightAmt: number
  shade: number // 0 = full daylight, 1 = black
  body: { x: number; y: number; r: number; color: string; glow: string; moon?: boolean }
  stars: boolean
  clouds: { color: string; opacity: number } | null
  birds: boolean
}

export const SKIES: Record<Period, Sky> = {
  morning: {
    top: '#b4cbe6',
    mid: '#e3dbe4',
    horizon: '#f9dcc4',
    haze: '#eed9d0',
    light: '#f4c7a1',
    lightAmt: 0.14,
    shade: 0.04,
    body: { x: 640, y: 610, r: 44, color: '#fff3dc', glow: '#ffd7a8' },
    stars: false,
    clouds: { color: '#fff1e8', opacity: 0.6 },
    birds: true,
  },
  noon: {
    top: '#98c1e6',
    mid: '#c6ddf0',
    horizon: '#edf4f8',
    haze: '#d3e2ec',
    light: '#fff8e7',
    lightAmt: 0.05,
    shade: 0,
    body: { x: 980, y: 220, r: 38, color: '#fffdf2', glow: '#fff4cc' },
    stars: false,
    clouds: { color: '#ffffff', opacity: 0.7 },
    birds: false,
  },
  afternoon: {
    top: '#a3a2cf',
    mid: '#e3b7bd',
    horizon: '#f8cfa3',
    haze: '#e6b5a3',
    light: '#f0a073',
    lightAmt: 0.2,
    shade: 0.14,
    body: { x: 1010, y: 600, r: 52, color: '#ffe0b0', glow: '#ffa477' },
    stars: false,
    clouds: { color: '#fbd6cc', opacity: 0.55 },
    birds: true,
  },
  night: {
    top: '#060a1c',
    mid: '#111a3b',
    horizon: '#2b3767',
    haze: '#3d4a85',
    light: '#2c3c74',
    lightAmt: 0.42,
    shade: 0.48,
    body: { x: 960, y: 210, r: 30, color: '#f5f1e4', glow: '#8ea2da', moon: true },
    stars: true,
    clouds: null,
    birds: false,
  },
}

// ---- scenes ------------------------------------------------------------------------------

export type Layer =
  | { kind: 'hills' | 'dunes'; base: number; amp: number; land?: string }
  | { kind: 'peaks'; base: number; amp: number; count: number; land?: string }
  | { kind: 'forest'; base: number; amp: number; scale: number; land?: string }
  | { kind: 'water'; top: number }

export type Scene = { id: SceneId; label: string; land: string; seed: number; layers: Layer[] }

export const SCENES: Scene[] = [
  {
    id: 'hills',
    label: 'Rolling hills',
    land: '#4f7f5d',
    seed: 11,
    layers: [
      { kind: 'hills', base: 640, amp: 55 },
      { kind: 'hills', base: 695, amp: 48 },
      { kind: 'hills', base: 755, amp: 42 },
      { kind: 'hills', base: 820, amp: 38 },
      { kind: 'hills', base: 905, amp: 30 },
    ],
  },
  {
    id: 'mountains',
    label: 'Mountains',
    land: '#3e566c',
    seed: 23,
    layers: [
      { kind: 'peaks', base: 640, amp: 290, count: 4 },
      { kind: 'peaks', base: 700, amp: 200, count: 6 },
      { kind: 'hills', base: 780, amp: 45 },
      { kind: 'forest', base: 845, amp: 35, scale: 0.8 },
      { kind: 'forest', base: 930, amp: 25, scale: 1.2 },
    ],
  },
  {
    // painted pastel ranges (lavender, dusty rose) over sage hills and two belts of pines
    id: 'valley',
    label: 'Painted valley',
    land: '#3f7a6a',
    seed: 41,
    layers: [
      { kind: 'peaks', base: 600, amp: 300, count: 4, land: '#8f86b8' },
      { kind: 'peaks', base: 680, amp: 220, count: 5, land: '#c98e94' },
      { kind: 'hills', base: 760, amp: 50, land: '#7aa597' },
      { kind: 'forest', base: 835, amp: 35, scale: 0.75, land: '#3f7a6a' },
      { kind: 'forest', base: 925, amp: 25, scale: 1.25, land: '#2c5a50' },
    ],
  },
  {
    id: 'lake',
    label: 'Still lake',
    land: '#3f5d55',
    seed: 7,
    layers: [
      { kind: 'peaks', base: 690, amp: 210, count: 4 },
      { kind: 'forest', base: 725, amp: 18, scale: 0.55 },
      { kind: 'water', top: 735 },
      { kind: 'forest', base: 935, amp: 18, scale: 1.25 },
    ],
  },
  {
    id: 'coast',
    label: 'Coast',
    land: '#5b7a6b',
    seed: 31,
    layers: [
      { kind: 'hills', base: 700, amp: 75 },
      { kind: 'water', top: 735 },
      { kind: 'dunes', base: 880, amp: 45, land: '#d9b98b' },
      { kind: 'dunes', base: 950, amp: 35, land: '#b89a6b' },
    ],
  },
  {
    id: 'forest',
    label: 'Forest',
    land: '#2f5646',
    seed: 5,
    layers: [
      { kind: 'hills', base: 640, amp: 50 },
      { kind: 'forest', base: 700, amp: 40, scale: 0.6 },
      { kind: 'forest', base: 780, amp: 38, scale: 0.85 },
      { kind: 'forest', base: 870, amp: 32, scale: 1.1 },
      { kind: 'forest', base: 960, amp: 22, scale: 1.45 },
    ],
  },
  {
    id: 'dunes',
    label: 'Desert dunes',
    land: '#c48b55',
    seed: 17,
    layers: [
      { kind: 'dunes', base: 660, amp: 70 },
      { kind: 'dunes', base: 735, amp: 62 },
      { kind: 'dunes', base: 815, amp: 55 },
      { kind: 'dunes', base: 905, amp: 48 },
    ],
  },
]

export const sceneById = (id: string): Scene => SCENES.find((s) => s.id === id) ?? SCENES[0]

/** The scene for today when "a different scene every day" is on. */
export function sceneOfTheDay(d: Date): SceneId {
  const start = new Date(d.getFullYear(), 0, 0)
  const day = Math.floor((d.getTime() - start.getTime()) / 86_400_000)
  return SCENES[day % SCENES.length].id
}
