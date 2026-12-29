import { useMutation, useQueryClient } from '@tanstack/react-query'
import { getJson, postJson, type Briefing, type Dinner } from '../api/client'

export function useRefreshBriefing() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => postJson<Briefing>('/api/briefing/refresh', {}),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['dashboard'] }),
  })
}

export function useSuggestDinner() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => getJson<Dinner>('/api/dinner/suggest'),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['dashboard'] }),
  })
}
