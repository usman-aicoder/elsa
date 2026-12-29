import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  getJson,
  postFile,
  postJson,
  type BackupInfo,
  type BackupsOut,
  type RestoreOut,
} from './api/client'

/** Settings → Backups: copies of my data off the Pi, and restoring one. */

const KEY = ['backups']
export const DOWNLOAD_URL = '/api/backups/download'

export const useBackups = () =>
  useQuery({ queryKey: KEY, queryFn: () => getJson<BackupsOut>('/api/backups') })

export type RestoreSource =
  | { kind: 'file'; file: File }
  | { kind: 'pi'; name: string }
  | { kind: 'drive'; drive: string; name: string }

export function useBackupActions() {
  const qc = useQueryClient()
  const listed = () => qc.invalidateQueries({ queryKey: KEY })
  return {
    onPi: useMutation({
      mutationFn: () => postJson<BackupInfo>('/api/backups', {}),
      onSuccess: listed,
    }),
    toDrive: useMutation({
      mutationFn: (drive: string) => postJson<BackupInfo>('/api/backups/drive', { drive }),
      onSuccess: listed,
    }),
    restore: useMutation({
      mutationFn: (from: RestoreSource) =>
        from.kind === 'file'
          ? postFile<RestoreOut>('/api/backups/restore', from.file, 'application/zip')
          : postJson<RestoreOut>('/api/backups/restore-from', {
              where: from.kind,
              name: from.name,
              ...(from.kind === 'drive' ? { drive: from.drive } : {}),
            }),
      // Every page shows the restored data: read everything again
      onSuccess: () => qc.invalidateQueries(),
    }),
  }
}
