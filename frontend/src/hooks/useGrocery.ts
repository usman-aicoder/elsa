import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  delJson,
  getJson,
  postJson,
  putJson,
  type GroceryState,
  type OfferResult,
  type OffersView,
} from '../api/client'

export type TranslateResult = { translated: number; unknown: number; state: GroceryState }

const KEY = ['grocery']
const OFFERS = ['grocery-offers']
const BASE = '/api/grocery'

export function useGrocery() {
  return useQuery({ queryKey: KEY, queryFn: () => getJson<GroceryState>(BASE) })
}

/** Every grocery call answers with the whole saved state, so the page just shows that. */
function useChangesState<V>(fn: (v: V) => Promise<GroceryState>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: (s) => {
      qc.setQueryData(KEY, s)
      qc.invalidateQueries({ queryKey: OFFERS }) // what a search would send follows the list
    },
  })
}

export function useGroceryActions() {
  return {
    add: useChangesState((v: { name: string; qty: number }) =>
      postJson<GroceryState>(`${BASE}/items`, v),
    ),
    accept: useChangesState((names: string[]) =>
      postJson<GroceryState>(`${BASE}/accept`, { names }),
    ),
    change: useChangesState((v: { id: string; qty?: number; status?: 'open' | 'done' }) =>
      putJson<GroceryState>(`${BASE}/items/${v.id}`, { qty: v.qty, status: v.status }),
    ),
    remove: useChangesState((v: { id: string; feedback?: 'skip' | 'never' }) =>
      delJson<GroceryState>(`${BASE}/items/${v.id}${v.feedback ? `?feedback=${v.feedback}` : ''}`),
    ),
    rule: useChangesState(
      (v: { kind: 'skip' | 'never' | 'always'; name: string; cadence?: string }) =>
        postJson<GroceryState>(`${BASE}/rules`, v),
    ),
    forget: useChangesState((id: string) => delJson<GroceryState>(`${BASE}/rules/${id}`)),
    clearDone: useChangesState(() => postJson<GroceryState>(`${BASE}/clear-done`, {})),
  }
}

/** What an offer search would send, and the last answer (kept for a day on the Pi). */
export function useOffers() {
  return useQuery({ queryKey: OFFERS, queryFn: () => getJson<OffersView>(`${BASE}/offers`) })
}

/** Search the web (Perplexity) for this week's prices of the list: only on a button. */
export function useFindOffers() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => postJson<OfferResult>(`${BASE}/offers`, {}),
    onSuccess: (last) => qc.setQueryData<OffersView>(OFFERS, (v) => (v ? { ...v, last } : v)),
  })
}

/** Ask the frontier model for English names of receipt lines the dictionary does not know. */
export function useTranslateNames() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => postJson<TranslateResult>(`${BASE}/products/translate`, {}),
    onSuccess: (r) => qc.setQueryData(KEY, r.state),
  })
}
