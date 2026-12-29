import { useQuery } from '@tanstack/react-query'
import { getJson, type Dashboard } from '../api/client'

export const DASHBOARD_REFRESH_MS = 60_000

export function useDashboard() {
  return useQuery({
    queryKey: ['dashboard'],
    queryFn: () => getJson<Dashboard>('/api/dashboard'),
    refetchInterval: DASHBOARD_REFRESH_MS,
    retry: 1,
  })
}
