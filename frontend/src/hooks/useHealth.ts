import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  del,
  getJson,
  postJson,
  putJson,
  type GoalIn,
  type HealthOverview,
  type HealthReading,
  type ReadingIn,
} from '../api/client'

const KEY = ['wellness']
const BASE = '/api/wellness'

export function useHealth() {
  return useQuery({ queryKey: KEY, queryFn: () => getJson<HealthOverview>(BASE) })
}

function useChange<V, R>(fn: (v: V) => Promise<R>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: KEY })
      qc.invalidateQueries({ queryKey: ['briefing'] })
    },
  })
}

export const useAddReading = () =>
  useChange((body: ReadingIn) => postJson<HealthReading>(`${BASE}/readings`, body))
export const useDeleteReading = () => useChange((id: string) => del(`${BASE}/readings/${id}`))
export const useSetGoal = () =>
  useChange((body: GoalIn) => putJson<HealthOverview>(`${BASE}/goals`, body))
