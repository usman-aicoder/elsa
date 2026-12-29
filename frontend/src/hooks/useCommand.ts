import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  postJson,
  type CommandResponse,
  type CommandResult,
  type ConfirmIn,
  type ToolName,
} from '../api/client'

type Saved = Extract<CommandResponse['items'][number], { type: 'saved' }>

/** Everything that changes data refreshes every list, so all screens show the files. */
function useRefreshAll() {
  const qc = useQueryClient()
  return () => {
    for (const key of ['dashboard', 'calendar', 'reminders', 'expenses', 'notes', 'food']) {
      qc.invalidateQueries({ queryKey: [key] })
    }
  }
}

export function useSendCommand() {
  const refresh = useRefreshAll()
  return useMutation({
    mutationFn: (text: string) => postJson<CommandResponse>('/api/command', { text }),
    // A confident note is saved straight away, so refresh in case it was one.
    onSuccess: (r) => r.items.some((i) => i.type === 'saved') && refresh(),
  })
}

export function useConfirmCommand() {
  const refresh = useRefreshAll()
  return useMutation({
    mutationFn: (body: ConfirmIn) => postJson<Saved | CommandResult>('/api/command/confirm', body),
    onSuccess: (r) => r.type === 'saved' && refresh(),
  })
}

export function useCancelCommand() {
  return useMutation({
    mutationFn: (body: { command_id: string; tool: ToolName }) =>
      postJson<void>('/api/command/cancel', body),
  })
}
