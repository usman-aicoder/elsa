import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  del,
  getJson,
  postJson,
  putJson,
  type FrontierStatus,
  type FrontierTest,
} from '../api/client'

const KEY = ['frontier']
const BASE = '/api/settings/frontier'

export type FrontierSave = {
  provider: string
  model: string
  /** Left out: the saved key stays. */
  key?: string
  commands: boolean
  answers: boolean
  receipts?: boolean
  food_photos?: boolean
  food_plan?: boolean
}

export function useFrontier() {
  return useQuery({ queryKey: KEY, queryFn: () => getJson<FrontierStatus>(BASE) })
}

export function useSaveFrontier() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: FrontierSave) => putJson<FrontierStatus>(BASE, v),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  })
}

export function useRemoveFrontier() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => del(BASE),
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  })
}

export function useTestFrontier() {
  return useMutation({ mutationFn: () => postJson<FrontierTest>(`${BASE}/test`, {}) })
}
