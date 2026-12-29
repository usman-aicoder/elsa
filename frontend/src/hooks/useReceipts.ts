import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  del,
  getJson,
  postFile,
  postJson,
  type Receipt,
  type ReceiptCommit,
  type ReceiptCommitted,
  type ReceiptDraft,
  type ReceiptsStatus,
} from '../api/client'

const BASE = '/api/receipts'

export function useReceiptsStatus() {
  return useQuery({
    queryKey: ['receipts', 'status'],
    queryFn: () => getJson<ReceiptsStatus>(`${BASE}/status`),
  })
}

export function useRecentReceipts() {
  return useQuery({
    queryKey: ['receipts', 'recent'],
    queryFn: () => getJson<Receipt[]>(`${BASE}?limit=200`),
  })
}

/** The picture or PDF goes up as the raw body; what comes back is only a proposal to check. */
export function useScanReceipt() {
  return useMutation({
    mutationFn: (file: File) =>
      postFile<ReceiptDraft>(`${BASE}/scan`, file, file.type || 'application/octet-stream'),
  })
}

/** A saved receipt made expenses, so everything that shows money looks again. */
export function useSaveReceipt() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: ReceiptCommit) => postJson<ReceiptCommitted>(BASE, body),
    onSuccess: () => qc.invalidateQueries(),
  })
}

/** One receipt, read again by the frontier model: only when the person asks for it. */
export function useRereadReceipt() {
  return useMutation({
    mutationFn: (draftId: string) =>
      postJson<ReceiptDraft>(`${BASE}/pending/${draftId}/frontier`, {}),
  })
}

export function useCancelDraft() {
  return useMutation({ mutationFn: (draftId: string) => del(`${BASE}/pending/${draftId}`) })
}

export function useDeleteReceipt() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { id: string; expenses: boolean }) =>
      del(`${BASE}/${v.id}?expenses=${v.expenses}`),
    onSuccess: () => qc.invalidateQueries(),
  })
}
