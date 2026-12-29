import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getJson, putJson, type ProfileIn, type ProfileOut } from '../api/client'

const KEY = ['profile']

export function useProfile() {
  return useQuery({
    queryKey: KEY,
    queryFn: () => getJson<ProfileOut>('/api/profile'),
    staleTime: Infinity, // changes only through useSaveProfile
    retry: 1,
  })
}

export function useSaveProfile() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (profile: ProfileIn) => putJson<ProfileOut>('/api/profile', profile),
    onSuccess: (saved) => {
      qc.setQueryData(KEY, saved)
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['calendar'] }) // birthdays and dates in the calendar
    },
  })
}
