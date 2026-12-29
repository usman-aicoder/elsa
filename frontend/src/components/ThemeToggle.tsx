import { Moon, SunMedium, SunMoon } from 'lucide-react'
import { setChoice, useTheme, type ThemeChoice } from '../theme'

const NEXT: Record<ThemeChoice, ThemeChoice> = { system: 'light', light: 'dark', dark: 'system' }
const LABEL: Record<ThemeChoice, string> = { system: 'Auto', light: 'Light', dark: 'Dark' }
const ICON = { system: SunMoon, light: SunMedium, dark: Moon }

/** One button that cycles Auto (dark 22–06) → Light → Dark. */
export default function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const { choice } = useTheme()
  const Icon = ICON[choice]
  return (
    <button
      type="button"
      onClick={() => setChoice(NEXT[choice])}
      aria-label={`Theme: ${LABEL[choice]}. Switch to ${LABEL[NEXT[choice]]}`}
      title={`Theme: ${LABEL[choice]}${choice === 'system' ? ' (dark from 22:00 to 06:00)' : ''}`}
      className="surface flex h-10 items-center gap-1.5 rounded-full px-3 text-sm font-medium text-slate-700 transition hover:text-slate-900"
    >
      <Icon className="size-4" aria-hidden="true" />
      <span className={compact ? 'sr-only sm:not-sr-only' : ''}>{LABEL[choice]}</span>
    </button>
  )
}
