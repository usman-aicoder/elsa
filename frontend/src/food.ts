import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { addDays, format, parseISO } from 'date-fns'
import {
  del,
  getJson,
  postJson,
  putJson,
  type Food,
  type FoodDay,
  type FoodIn,
  type FoodOut,
  type Meal,
} from './api/client'

/** The week plan: breakfast, lunch and dinner from my foods (FOOD.md). */

export const MEALS: { value: Meal; label: string }[] = [
  { value: 'breakfast', label: 'Breakfast' },
  { value: 'lunch', label: 'Lunch' },
  { value: 'dinner', label: 'Dinner' },
]

export const mealLabel = (meal: Meal) => MEALS.find((m) => m.value === meal)!.label

export const kcal = (n: number | null | undefined) => (n == null ? '' : `${n} kcal`)

/** "about 350 kcal": the starter foods' numbers are rough, and so are most typed ones. */
export const aboutKcal = (n: number | null | undefined) => (n == null ? '' : `about ${n} kcal`)

export const shiftWeek = (start: string, weeks: number) =>
  format(addDays(parseISO(start), weeks * 7), 'yyyy-MM-dd')

export function weekLabel(start: string): string {
  const from = parseISO(start)
  const to = addDays(from, 6)
  return from.getMonth() === to.getMonth()
    ? `${format(from, 'd')}–${format(to, 'd MMM')}`
    : `${format(from, 'd MMM')} – ${format(to, 'd MMM')}`
}

/** "1,480 of 2,000 kcal", or just the total without a target; when a dish has no calories
 * set, the total says so instead of a vague "at least". `short` (a narrow day card): "700+". */
export function dayCalories(
  day: FoodDay,
  target: number | null | undefined,
  short = false,
): string {
  if (day.calories == null) return ''
  const total = day.calories.toLocaleString('en-GB')
  const of = target ? ` of ${target.toLocaleString('en-GB')}` : ''
  if (day.complete) return `${total}${of} kcal`
  return short ? `${total}+${of} kcal` : `${total}${of} kcal planned · a dish has no calories yet`
}

// --- data ------------------------------------------------------------------------------

/** `week`: any day in it; undefined = this week. */
export const useFood = (week?: string) =>
  useQuery({
    queryKey: ['food', week ?? 'this'],
    queryFn: () => getJson<FoodOut>(week ? `/api/food?week=${week}` : '/api/food'),
    retry: (count, error) => !/not found/i.test(error.message) && count < 2,
  })

export const useFoodLibrary = () =>
  useQuery({
    queryKey: ['food-library'],
    queryFn: () => getJson<FoodIn[]>('/api/food/library'),
    staleTime: Infinity, // ships with the backend
  })

export function useFoodActions() {
  const qc = useQueryClient()
  const onSuccess = () => {
    qc.invalidateQueries({ queryKey: ['food'] })
    qc.invalidateQueries({ queryKey: ['briefing'] }) // tonight's dinner
  }
  return {
    addFood: useMutation({
      mutationFn: (body: FoodIn) => postJson<Food>('/api/foods', body),
      onSuccess,
    }),
    updateFood: useMutation({
      mutationFn: ({ id, body }: { id: string; body: FoodIn }) =>
        putJson<Food>(`/api/foods/${id}`, body),
      onSuccess,
    }),
    removeFood: useMutation({
      mutationFn: (id: string) => del(`/api/foods/${id}`),
      onSuccess,
    }),
    setDiet: useMutation({
      mutationFn: (calories: number | null) => putJson('/api/food/diet', { calories }),
      onSuccess,
    }),
    setup: useMutation({
      mutationFn: (foods: { name: string; meals?: Meal[] }[]) =>
        postJson<FoodOut>('/api/food/setup', { foods }),
      onSuccess,
    }),
    replan: useMutation({
      mutationFn: (week: string) => postJson<FoodOut>('/api/food/plan', { week }),
      onSuccess,
    }),
    /** `food`: put this food there (null empties it); `swap`: Elsa picks something else;
     *  `name`: a food by name, added to my foods when it is new. */
    setSlot: useMutation({
      mutationFn: ({
        date,
        meal,
        ...body
      }: {
        date: string
        meal: Meal
        food?: string | null
        swap?: boolean
        name?: string
      }) => putJson<FoodDay>(`/api/food/plan/${date}/${meal}`, body),
      onSuccess,
    }),
  }
}
