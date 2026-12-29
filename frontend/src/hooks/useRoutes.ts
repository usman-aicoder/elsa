import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getJson, putJson, type RouteSettings } from '../api/client'

const KEY = ['route-settings']
const BASE = '/api/settings/routes'

export function useRouteSettings() {
  return useQuery({ queryKey: KEY, queryFn: () => getJson<RouteSettings>(BASE) })
}

export function useSaveHome() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (home: string) => putJson<RouteSettings>(BASE, { home }),
    onSuccess: (data) => qc.setQueryData(KEY, data),
  })
}
