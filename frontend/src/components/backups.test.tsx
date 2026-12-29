import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { BackupsOut } from '../api/client'
import BackupSettings from './BackupSettings'

const LIST: BackupsOut = {
  on_pi: [{ name: '2026-11-02_031500', at: '2026-11-02T03:15:00', files: 9, size: 8200 }],
  drives: [
    {
      id: '/media/pi/STICK',
      label: 'STICK',
      free_bytes: 3 * 1024 ** 3,
      total_bytes: 8 * 1024 ** 3,
      backups: [{ name: '2026-11-01_200000', at: '2026-11-01T20:00:00', files: 8, size: 7000 }],
    },
  ],
}
const RESTORED = { restored: ['calendar.md', 'notes.md'], skipped: [], safety_backup: 'safe' }

const calls: { url: string; body?: unknown; type?: string }[] = []

function serve(list: BackupsOut = LIST) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (!init?.method || init.method === 'GET') return new Response(JSON.stringify(list))
      const type = (init.headers as Record<string, string>)['Content-Type']
      calls.push({
        url,
        type,
        body: type === 'application/json' ? JSON.parse(String(init.body)) : init.body,
      })
      if (url.includes('restore')) return new Response(JSON.stringify(RESTORED))
      return new Response(JSON.stringify(list.on_pi[0]))
    }),
  )
}

function wrap() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <BackupSettings />
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  calls.length = 0
})
afterEach(() => vi.unstubAllGlobals())

describe('Backups in Settings', () => {
  it('downloads a backup file to this computer', async () => {
    serve()
    wrap()
    const link = screen.getByRole('link', { name: 'Download a backup' })
    expect(link).toHaveAttribute('href', '/api/backups/download')
    expect(link).toHaveAttribute('download')
  })

  it('backs up to the USB drive plugged into the Pi', async () => {
    serve()
    wrap()
    fireEvent.click(await screen.findByRole('button', { name: 'Back up to STICK' }))
    expect(await screen.findByText(/Backed up to STICK. You can remove the drive./)).toBeVisible()
    expect(calls[0]).toEqual({
      url: '/api/backups/drive',
      type: 'application/json',
      body: { drive: '/media/pi/STICK' },
    })
    expect(screen.getByText(/3.0 GB free/)).toBeInTheDocument()
  })

  it('asks before restoring from the drive, and says where the old data went', async () => {
    serve()
    wrap()
    fireEvent.click(
      await screen.findByRole('button', { name: 'Restore the backup from Sun 1 Nov 2026, 20:00' }),
    )
    const ask = screen.getByRole('alertdialog', { name: 'Restore a backup' })
    expect(calls).toHaveLength(0) // nothing happens before Restore is pressed
    fireEvent.click(within(ask).getByRole('button', { name: 'Restore' }))
    expect(await screen.findByText(/Restored 2 files from STICK/)).toBeInTheDocument()
    expect(screen.getByText(/kept on the Pi \(safe\)/)).toBeInTheDocument()
    expect(calls[0].body).toEqual({
      where: 'drive',
      name: '2026-11-01_200000',
      drive: '/media/pi/STICK',
    })
  })

  it('restores a backup file chosen on this computer', async () => {
    serve()
    wrap()
    const file = new File(['zip bytes'], 'elsa-backup.zip', { type: 'application/zip' })
    fireEvent.change(screen.getByLabelText('Backup file to restore'), {
      target: { files: [file] },
    })
    expect(screen.getByText('elsa-backup.zip')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Restore' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toMatchObject({ url: '/api/backups/restore', type: 'application/zip' })
    expect(calls[0].body).toBe(file)
  })

  it('says when no drive is plugged in', async () => {
    serve({ on_pi: [], drives: [] })
    wrap()
    expect(await screen.findByText(/No USB drive is plugged into the Pi/)).toBeInTheDocument()
    expect(screen.getByText('No backups yet.')).toBeInTheDocument()
  })
})
