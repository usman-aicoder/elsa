import { render, screen } from '@testing-library/react'
import type { Status } from '../api/client'
import SystemTile from './SystemTile'

const status: Status = {
  time: '2026-10-30T11:40:49+01:00',
  timezone: 'Europe/Stockholm',
  system_uptime_s: 3600,
  app_uptime_s: 60,
  ram: { total_mb: 1846, available_mb: 912 },
  cpu_temp_c: 48.7,
  needle: { state: 'loaded', error: null, load_seconds: 2.1 },
  speech: { state: 'loaded', error: null, load_seconds: 0.4 },
  model: { name: 'qwen2.5:0.5b', ollama_reachable: true, available: true, error: null },
}

describe('SystemTile', () => {
  it('shows a loading state', () => {
    render(<SystemTile status={undefined} isLoading isOffline={false} />)
    expect(screen.getByText('Checking the Pi…')).toBeInTheDocument()
  })

  it('shows Pi details when online', () => {
    render(<SystemTile status={status} isLoading={false} isOffline={false} />)
    expect(screen.getByText('Online')).toBeInTheDocument()
    expect(screen.getByText('912 / 1846 MB')).toBeInTheDocument()
    expect(screen.getByText('48.7 °C')).toBeInTheDocument()
    expect(screen.getAllByText('Loaded')).toHaveLength(2) // Needle and voice
    expect(screen.getByText('qwen2.5:0.5b: Available')).toBeInTheDocument()
  })

  it('shows offline when the backend stops answering, even with old data', () => {
    render(<SystemTile status={status} isLoading={false} isOffline />)
    expect(screen.getByText('Offline')).toBeInTheDocument()
    expect(screen.queryByText('Online')).not.toBeInTheDocument()
  })

  it('shows the model as unavailable when Ollama is stopped', () => {
    const down = {
      ...status,
      cpu_temp_c: null,
      model: { ...status.model, ollama_reachable: false, available: false, error: 'ConnectError' },
    }
    render(<SystemTile status={down} isLoading={false} isOffline={false} />)
    expect(screen.getByText('qwen2.5:0.5b: Unavailable')).toBeInTheDocument()
    expect(screen.getByText('—')).toBeInTheDocument()
  })

  it('shows whether voice (Whistle) loaded, with the reason on hover', () => {
    const broken = {
      ...status,
      speech: { state: 'error', error: 'FileNotFoundError: whistle.cact', load_seconds: 0 },
    }
    render(<SystemTile status={broken} isLoading={false} isOffline={false} />)
    expect(screen.getByText('Voice')).toBeInTheDocument()
    expect(screen.getByText('Failed to load')).toHaveAttribute(
      'title',
      'FileNotFoundError: whistle.cact',
    )
  })

  it('shows a Needle load failure', () => {
    const broken = { ...status, needle: { state: 'error', error: 'boom', load_seconds: 0 } }
    render(<SystemTile status={broken} isLoading={false} isOffline={false} />)
    expect(screen.getByText('Failed to load')).toBeInTheDocument()
  })
})
