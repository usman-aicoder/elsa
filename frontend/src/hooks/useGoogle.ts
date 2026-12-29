import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { del, getJson, postJson, putJson, type GoogleStatus, type MailSummary } from '../api/client'

const KEY = ['google']
const BASE = '/api/settings/google'

export function useGoogle() {
  return useQuery({ queryKey: KEY, queryFn: () => getJson<GoogleStatus>(BASE) })
}

/** Unread mail from the copy on the Pi. Refreshed every 5 minutes, like the Pi refreshes it. */
export function useMail() {
  return useQuery({
    queryKey: ['mail'],
    queryFn: () => getJson<MailSummary>('/api/mail'),
    refetchInterval: 5 * 60_000,
  })
}

/** After a Google change, the calendar, mail and settings all look again. */
function useChange<V, R = unknown>(fn: (v: V) => Promise<R>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: () => qc.invalidateQueries(),
  })
}

export const useSaveGoogleClient = () =>
  useChange((v: { client_id: string; client_secret: string }) =>
    putJson<GoogleStatus>(`${BASE}/client`, v),
  )
export const useGoogleConnect = () =>
  useMutation({
    mutationFn: (v: { calendar: boolean; gmail: boolean; drafts?: boolean }) =>
      postJson<{ auth_url: string }>(`${BASE}/connect`, v),
  })
export const useGoogleFinish = () =>
  useChange((url: string) => postJson<GoogleStatus>(`${BASE}/finish`, { url }))
export const useGoogleSync = () => useChange(() => postJson<GoogleStatus>(`${BASE}/sync`, {}))
export const useGoogleSendUpcoming = () =>
  useChange(() => postJson<{ queued: number; status: GoogleStatus }>(`${BASE}/send-upcoming`, {}))
export const useGoogleDisconnect = () => useChange(() => del(BASE))
export const useGoogleForget = () => useChange(() => del(`${BASE}/client`))
