import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  del,
  getJson,
  postJson,
  putJson,
  type KeyStatus,
  type KeyTest,
  type SettingsOut,
} from '../api/client'

const KEY = ['settings']

export function useSettings() {
  return useQuery({ queryKey: KEY, queryFn: () => getJson<SettingsOut>('/api/settings') })
}

export function useSaveKey() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (key: string) => putJson<KeyStatus>('/api/settings/perplexity-key', { key }),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  })
}

export function useRemoveKey() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => del('/api/settings/perplexity-key'),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  })
}

export function useTestKey() {
  return useMutation({
    mutationFn: () => postJson<KeyTest>('/api/settings/perplexity-key/test', {}),
  })
}
