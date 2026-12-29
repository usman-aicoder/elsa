import { format } from 'date-fns'
import { BellRing, CalendarDays, CloudSun, Sunrise, type LucideIcon } from 'lucide-react'
import type { Briefing } from '../api/client'
import { useRefreshBriefing } from '../hooks/useBriefing'
import Tile, { Empty, type Tone } from './Tile'

// Each part of the briefing gets a small icon, so the paragraph can be scanned. Health is
// left out here on purpose: each person gets theirs in their own Telegram chat.
const PART: Record<string, { icon: LucideIcon; tone: Tone; label: string }> = {
  weather: { icon: CloudSun, tone: 'water', label: 'Weather' },
  plans: { icon: CalendarDays, tone: 'move', label: 'Plans' },
  reminders: { icon: BellRing, tone: 'food', label: 'Reminders and food' },
}

function Row({ name, children }: { name: string; children: React.ReactNode }) {
  const part = PART[name] ?? { icon: Sunrise, tone: 'streak' as Tone, label: name }
  const Icon = part.icon
  return (
    <div className="flex gap-3">
      <span
        className={`tone-${part.tone} tone-chip mt-0.5 grid size-7 shrink-0 place-items-center rounded-full`}
        aria-hidden="true"
      >
        <Icon className="size-3.5" />
      </span>
      <div className="min-w-0 text-[15px] leading-relaxed text-slate-700">
        <span className="sr-only">{part.label}: </span>
        <div data-testid="briefing-part" className="inline">
          {children}
        </div>
      </div>
    </div>
  )
}

export default function BriefingTile({ briefing }: { briefing: Briefing | null }) {
  const refresh = useRefreshBriefing()
  const button = (
    <button
      type="button"
      onClick={() => refresh.mutate()}
      disabled={refresh.isPending}
      className="rounded-lg px-2 py-1 text-xs font-medium text-sky-700 hover:bg-sky-50 disabled:opacity-50"
    >
      {refresh.isPending ? 'Writing…' : 'Refresh'}
    </button>
  )
  const stamp = briefing && (
    <p className="mt-4 text-xs text-slate-500">
      Written at {format(new Date(briefing.generated_at), 'HH:mm')}
      {briefing.summary_by === 'code' && ' · without Qwen'}
    </p>
  )
  return (
    <Tile title="Morning briefing" icon={Sunrise} badge={button}>
      {briefing && (briefing.parts?.length ?? 0) > 0 ? (
        <>
          <div className="space-y-3">
            {briefing.parts!.map((p) => (
              <Row key={p.name} name={p.name}>
                {p.text}
              </Row>
            ))}
          </div>
          {stamp}
        </>
      ) : briefing ? (
        <>
          <div className="space-y-3">
            <Row name="weather">{briefing.summary}</Row>
            <Row name="plans">
              {(briefing.agenda?.length ?? 0) > 0 ? (
                <ul aria-label="Today" className="space-y-0.5">
                  {briefing.agenda!.map((line, i) => (
                    <li key={i} className="flex gap-2">
                      <span aria-hidden="true" className="text-slate-400">
                        •
                      </span>
                      {line}
                    </li>
                  ))}
                </ul>
              ) : (
                'Nothing planned today.'
              )}
            </Row>
            {briefing.dinner && <Row name="reminders">{briefing.dinner.line}</Row>}
          </div>
          {stamp}
        </>
      ) : (
        <Empty>No briefing yet today. It is written at 05:30, or press Refresh.</Empty>
      )}
      {refresh.isError && (
        <p role="alert" className="mt-2 text-sm text-rose-700">
          {refresh.error.message}
        </p>
      )}
    </Tile>
  )
}
