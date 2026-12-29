import { Cpu } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Status } from '../api/client'
import Tile from './Tile'

type Props = {
  status: Status | undefined
  isLoading: boolean
  isOffline: boolean
}

const NEEDLE_LABEL: Record<string, string> = {
  loaded: 'Loaded',
  loading: 'Loading…',
  error: 'Failed to load',
  disabled: 'Disabled',
}

function modelLabel(model: Status['model']): string {
  if (model.available) return 'Available'
  if (model.ollama_reachable) return 'Not installed'
  return 'Unavailable'
}

export default function SystemTile({ status, isLoading, isOffline }: Props) {
  if (isLoading) {
    return (
      <Tile title="System" icon={Cpu}>
        <p className="text-slate-500">Checking the Pi…</p>
      </Tile>
    )
  }

  if (isOffline || !status) {
    return (
      <Tile title="System" icon={Cpu} badge={<Badge ok={false}>Offline</Badge>}>
        <p className="text-slate-600">The Pi is not answering.</p>
      </Tile>
    )
  }

  const { ram, needle, model } = status
  return (
    <Tile title="System" icon={Cpu} badge={<Badge ok>Online</Badge>}>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
        <dt className="text-slate-500">RAM free</dt>
        <dd>
          {ram.available_mb} / {ram.total_mb} MB
        </dd>
        <dt className="text-slate-500">CPU temp</dt>
        <dd>{status.cpu_temp_c == null ? '—' : `${status.cpu_temp_c} °C`}</dd>
        <dt className="text-slate-500">Needle</dt>
        <dd title={needle.error ?? undefined}>{NEEDLE_LABEL[needle.state] ?? needle.state}</dd>
        {status.speech && ( // missing on a Pi from before voice
          <>
            <dt className="text-slate-500">Voice</dt>
            <dd title={status.speech.error ?? undefined}>
              {NEEDLE_LABEL[status.speech.state] ?? status.speech.state}
            </dd>
          </>
        )}
        <dt className="text-slate-500">Model</dt>
        <dd title={model.name}>
          {model.name}: {modelLabel(model)}
        </dd>
      </dl>
    </Tile>
  )
}

function Badge({ ok, children }: { ok: boolean; children: ReactNode }) {
  const color = ok ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'
  return <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${color}`}>{children}</span>
}
