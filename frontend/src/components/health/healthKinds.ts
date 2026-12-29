import {
  Activity,
  Droplet,
  Footprints,
  GlassWater,
  Scale,
  Sparkles,
  Utensils,
  type LucideIcon,
} from 'lucide-react'
import type { HealthKind } from '../../api/client'
import type { Tone } from '../Tile'

/** What can be logged, with its unit, colour and icon: the same everywhere on the page. */
export const KINDS: { value: HealthKind; label: string; unit: string }[] = [
  { value: 'weight', label: 'Weight', unit: 'kg' },
  { value: 'sugar', label: 'Blood sugar', unit: 'mmol/L' },
  { value: 'calories', label: 'Calories', unit: 'kcal' },
  { value: 'steps', label: 'Steps', unit: 'steps' },
  { value: 'activity', label: 'Activity', unit: 'min' },
  { value: 'water', label: 'Water', unit: 'glasses' },
]
// logged from Telegram's break buttons only, so not in the forms
const SHOWN = [...KINDS, { value: 'breaks', label: 'Break', unit: '' }]
export const label = (k: string) => SHOWN.find((x) => x.value === k)?.label ?? k
export const unit = (k: string) => SHOWN.find((x) => x.value === k)?.unit ?? ''

export const TONE: Record<string, Tone> = {
  calories: 'food',
  water: 'water',
  activity: 'move',
  steps: 'move',
  breaks: 'streak',
  weight: 'neutral',
  sugar: 'neutral',
}
export const ICON: Record<string, LucideIcon> = {
  calories: Utensils,
  water: GlassWater,
  activity: Activity,
  steps: Footprints,
  breaks: Sparkles,
  weight: Scale,
  sugar: Droplet,
}

/** 1350 -> "1 350", like Elsa writes it everywhere else. */
export function num(n: number): string {
  const whole = Math.round(n)
  if (Math.abs(n - whole) > 0.001) return String(Math.round(n * 10) / 10)
  return String(whole).replace(/\B(?=(\d{3})+(?!\d))/g, ' ')
}

export const day = (iso: string) => {
  const d = new Date(iso.slice(0, 10) + 'T12:00:00')
  return `${d.getDate()} ${d.toLocaleString('en-GB', { month: 'short' })}`
}

export const weekday = (iso: string) =>
  new Date(iso.slice(0, 10) + 'T12:00:00').toLocaleDateString('en-GB', { weekday: 'short' })

export const cap = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s)
