import { useQuery } from '@tanstack/react-query'
import { getJson, type Status } from '../api/client'

export const STATUS_REFRESH_MS = 10_000

export function useStatus() {
  return useQuery({
    queryKey: ['status'],
    queryFn: () => getJson<Status>('/api/status'),
    refetchInterval: STATUS_REFRESH_MS,
    // No retries: a stopped backend should show as offline at the next refresh.
    retry: false,
  })
}
