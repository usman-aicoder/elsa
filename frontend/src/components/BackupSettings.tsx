import { format, parseISO } from 'date-fns'
import { Download, HardDrive, RotateCcw, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import type { BackupInfo } from '../api/client'
import { DOWNLOAD_URL, useBackupActions, useBackups, type RestoreSource } from '../backups'
import { primaryButton } from '../forms/FormParts'
import { Section } from './ui/controls'

const secondary =
  'inline-flex items-center gap-1.5 rounded-full border border-slate-900/10 px-4 py-1.5 text-sm font-medium hover:bg-slate-900/5 disabled:opacity-50'

function when(b: BackupInfo): string {
  return b.at ? format(parseISO(b.at), 'EEE d MMM yyyy, HH:mm') : b.name
}

function size(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}

function BackupList({
  list,
  onRestore,
}: {
  list: BackupInfo[]
  onRestore: (b: BackupInfo) => void
}) {
  if (list.length === 0) return <p className="text-sm text-slate-600">No backups yet.</p>
  return (
    <ul className="divide-y divide-slate-900/[0.06] text-sm">
      {list.slice(0, 5).map((b) => (
        <li key={b.name} className="flex items-center gap-3 py-1.5">
          <span className="min-w-0 flex-1">
            {when(b)}{' '}
            <span className="text-slate-500">
              · {b.files} files, {size(b.size)}
            </span>
          </span>
          <button
            type="button"
            onClick={() => onRestore(b)}
            aria-label={`Restore the backup from ${when(b)}`}
            className="inline-flex items-center gap-1 rounded-full px-3 py-1 text-sky-800 hover:bg-sky-50"
          >
            <RotateCcw className="size-3.5" aria-hidden="true" />
            Restore
          </button>
        </li>
      ))}
    </ul>
  )
}

/**
 * Copies of my data that do not live on the Pi's SD card: a zip downloaded to this computer
 * (then onto a USB stick or any drive), or a copy on a USB drive plugged into the Pi.
 */
export default function BackupSettings() {
  const backups = useBackups()
  const act = useBackupActions()
  const fileInput = useRef<HTMLInputElement>(null)
  const [pending, setPending] = useState<{ label: string; from: RestoreSource } | null>(null)
  const [done, setDone] = useState<string | null>(null)

  function ask(label: string, from: RestoreSource) {
    act.restore.reset()
    setDone(null)
    setPending({ label, from })
  }

  function confirm() {
    if (!pending) return
    const { label, from } = pending
    act.restore.mutate(from, {
      onSuccess: (r) => {
        setPending(null)
        setDone(
          `Restored ${r.restored.length} files from ${label}. Your data from just before is kept on the Pi (${r.safety_backup}).`,
        )
      },
    })
  }

  const error = act.restore.error ?? act.toDrive.error ?? act.onPi.error ?? backups.error
  const drives = backups.data?.drives ?? []

  return (
    <Section
      title="Backups"
      description="Keep a copy of your data away from the Pi, so nothing is lost if its SD card fails. A backup has your calendar, reminders, expenses, receipt items, notes, circles, food and the look. Receipt photos stay on the Pi (they would make the backup large). The Perplexity key is never in it."
    >
      <div className="space-y-2">
        <h3 className="text-sm font-semibold text-slate-800">On this computer</h3>
        <p className="text-sm text-slate-600">
          Download a backup file, then save it on a USB stick or another drive.
        </p>
        <div className="flex flex-wrap gap-2">
          <a
            href={DOWNLOAD_URL}
            download
            className={`${primaryButton} inline-flex items-center gap-1.5`}
          >
            <Download className="size-4" aria-hidden="true" />
            Download a backup
          </a>
          <button type="button" onClick={() => fileInput.current?.click()} className={secondary}>
            <Upload className="size-4" aria-hidden="true" />
            Restore from a file…
          </button>
          <input
            ref={fileInput}
            type="file"
            accept=".zip,application/zip"
            aria-label="Backup file to restore"
            className="sr-only"
            onChange={(e) => {
              const file = e.target.files?.[0]
              e.target.value = ''
              if (file) ask(file.name, { kind: 'file', file })
            }}
          />
        </div>
      </div>

      <div className="space-y-2 border-t border-slate-900/[0.06] pt-3">
        <h3 className="text-sm font-semibold text-slate-800">USB drive on the Pi</h3>
        {backups.isPending && <p className="text-sm text-slate-600">Looking for drives…</p>}
        {backups.data && drives.length === 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-sm text-slate-600">
              No USB drive is plugged into the Pi. Plug one in, then look again.
            </p>
            <button type="button" onClick={() => backups.refetch()} className={secondary}>
              Look again
            </button>
          </div>
        )}
        {drives.map((d) => (
          <div key={d.id} className="space-y-2 rounded-2xl bg-slate-900/[0.03] p-3">
            <div className="flex flex-wrap items-center gap-2">
              <HardDrive className="size-4 text-slate-600" aria-hidden="true" />
              <span className="flex-1 text-sm font-medium">
                {d.label}
                {d.total_bytes > 0 && (
                  <span className="font-normal text-slate-500"> · {size(d.free_bytes)} free</span>
                )}
              </span>
              <button
                type="button"
                onClick={() => {
                  setDone(null)
                  act.toDrive.mutate(d.id, {
                    onSuccess: () => setDone(`Backed up to ${d.label}. You can remove the drive.`),
                  })
                }}
                disabled={act.toDrive.isPending}
                className={primaryButton}
              >
                {act.toDrive.isPending ? 'Backing up…' : `Back up to ${d.label}`}
              </button>
            </div>
            <BackupList
              list={d.backups}
              onRestore={(b) =>
                ask(`${d.label}, ${when(b)}`, { kind: 'drive', drive: d.id, name: b.name })
              }
            />
          </div>
        ))}
      </div>

      <div className="space-y-2 border-t border-slate-900/[0.06] pt-3">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="flex-1 text-sm font-semibold text-slate-800">
            On the Pi <span className="font-normal text-slate-500">(every night)</span>
          </h3>
          <button
            type="button"
            onClick={() => {
              setDone(null)
              act.onPi.mutate(undefined, { onSuccess: () => setDone('Backed up on the Pi.') })
            }}
            disabled={act.onPi.isPending}
            className={secondary}
          >
            Back up now
          </button>
        </div>
        {backups.data && (
          <BackupList
            list={backups.data.on_pi}
            onRestore={(b) => ask(`the Pi, ${when(b)}`, { kind: 'pi', name: b.name })}
          />
        )}
      </div>

      {pending && (
        <div
          role="alertdialog"
          aria-label="Restore a backup"
          className="rounded-2xl bg-amber-50 p-3 text-sm text-amber-950"
        >
          <p>
            Replace your data with the backup from <strong>{pending.label}</strong>? A copy of your
            data as it is now is kept on the Pi first, so this can be undone.
          </p>
          <div className="mt-2 flex gap-2">
            <button
              type="button"
              onClick={confirm}
              disabled={act.restore.isPending}
              className={primaryButton}
            >
              {act.restore.isPending ? 'Restoring…' : 'Restore'}
            </button>
            <button type="button" onClick={() => setPending(null)} className={secondary}>
              Cancel
            </button>
          </div>
        </div>
      )}
      {done && (
        <p role="status" className="text-sm text-emerald-800">
          ✓ {done}
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-rose-700">
          {error.message}
        </p>
      )}
    </Section>
  )
}
