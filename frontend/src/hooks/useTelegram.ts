import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  del,
  getJson,
  postJson,
  putJson,
  type TelegramStatus,
  type TelegramTest,
} from '../api/client'

const KEY = ['telegram']
const BASE = '/api/settings/telegram'

/** While a pairing code is showing, look every 3 seconds so the page notices the chat joined. */
export function useTelegram() {
  return useQuery({
    queryKey: KEY,
    queryFn: () => getJson<TelegramStatus>(BASE),
    refetchInterval: (q) => (q.state.data?.bots.some((b) => b.pairing_code) ? 3000 : false),
  })
}

function useChange<V = void>(fn: (v: V) => Promise<unknown>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  })
}

const bot = (id: string) => `${BASE}/bots/${id}`

/** One more bot (a person's own), by its token. */
export const useAddTelegramBot = () =>
  useChange((token: string) => postJson<TelegramStatus>(`${BASE}/bots`, { token }))
export const useRemoveTelegramBot = () => useChange((id: string) => del(bot(id)))
export const useTelegramPairing = () =>
  useChange((botId: string) => postJson<TelegramStatus>(`${bot(botId)}/pair`, {}))
export const useTelegramUnpair = () =>
  useChange((v: { botId: string; chatId: string }) => del(`${bot(v.botId)}/chats/${v.chatId}`))
export const useTelegramOptions = () =>
  useChange(
    (o: {
      botId: string
      chatId: string
      notify_briefing: boolean
      notify_reminders: boolean
      mail?: boolean
      person?: string
    }) =>
      putJson<TelegramStatus>(`${bot(o.botId)}/chats/${o.chatId}/options`, {
        notify_briefing: o.notify_briefing,
        notify_reminders: o.notify_reminders,
        mail: o.mail,
        person: o.person,
      }),
  )

export function useTelegramTest() {
  return useMutation({
    mutationFn: (v: { botId: string; chatId: string }) =>
      postJson<TelegramTest>(`${bot(v.botId)}/chats/${v.chatId}/test`, {}),
  })
}
