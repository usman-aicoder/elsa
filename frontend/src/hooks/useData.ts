import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  del,
  getJson,
  postJson,
  putJson,
  type CalendarEvent,
  type Expense,
  type Note,
  type Occasion,
  type PeriodTotal,
  type Preferences,
  type Reminder,
} from '../api/client'

const range = (from: string, to: string) => `from=${from}&to=${to}`

export const useEvents = (from: string, to: string) =>
  useQuery({
    queryKey: ['calendar', from, to],
    queryFn: () => getJson<CalendarEvent[]>(`/api/calendar?${range(from, to)}`),
  })

/** Birthdays and important dates (from Circles and the profile) on their days. */
export const useOccasions = (from: string, to: string) =>
  useQuery({
    queryKey: ['calendar', 'dates', from, to],
    queryFn: () => getJson<Occasion[]>(`/api/calendar/dates?${range(from, to)}`),
  })

export const useReminders = () =>
  useQuery({ queryKey: ['reminders'], queryFn: () => getJson<Reminder[]>('/api/reminders') })

export const useExpenses = (from: string, to: string) =>
  useQuery({
    queryKey: ['expenses', from, to],
    queryFn: () => getJson<Expense[]>(`/api/expenses?${range(from, to)}`),
  })

export const useExpenseSummary = (day: string) =>
  useQuery({
    queryKey: ['expenses', 'summary', day],
    queryFn: () => getJson<PeriodTotal>(`/api/expenses/summary?period=month&day=${day}`),
  })

export const useNotes = () =>
  useQuery({ queryKey: ['notes'], queryFn: () => getJson<Note[]>('/api/notes') })

export const usePreferences = () =>
  useQuery({
    queryKey: ['preferences'],
    queryFn: () => getJson<Preferences>('/api/preferences'),
    staleTime: 60_000,
  })

/**
 * Create / update / delete for one resource. After any change the resource and the
 * dashboard are refetched, so every screen shows what is now in the file.
 */
export function useCrud<In, Out>(resource: string, basePath: string) {
  const qc = useQueryClient()
  const onSuccess = () => {
    qc.invalidateQueries({ queryKey: [resource] })
    qc.invalidateQueries({ queryKey: ['dashboard'] })
  }
  return {
    create: useMutation({ mutationFn: (body: In) => postJson<Out>(basePath, body), onSuccess }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: string; body: In }) =>
        putJson<Out>(`${basePath}/${id}`, body),
      onSuccess,
    }),
    remove: useMutation({ mutationFn: (id: string) => del(`${basePath}/${id}`), onSuccess }),
  }
}

export function useSetReminderDone() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, done }: { id: string; done: boolean }) =>
      postJson<Reminder>(`/api/reminders/${id}/done`, { done }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['reminders'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
}
