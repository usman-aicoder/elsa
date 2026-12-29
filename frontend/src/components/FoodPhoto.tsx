import { useMutation } from '@tanstack/react-query'
import { Camera } from 'lucide-react'
import { postFile, type FoodDraft } from '../api/client'
import { quietButton } from '../forms/FormParts'
import { useFrontier } from '../hooks/useFrontier'
import FoodEstimate from './FoodEstimate'

/** Health page: a photo of food → the frontier model's estimate → corrected here → logged.
 *  Only when "Estimate calories from food photos" is on. The photo is not kept. */
export default function FoodPhoto({ person }: { person: string }) {
  const frontier = useFrontier()
  const estimate = useMutation({
    mutationFn: (file: File) =>
      postFile<FoodDraft>(
        `/api/wellness/food-photo?person=${encodeURIComponent(person)}`,
        file,
        file.type || 'image/jpeg',
      ),
  })
  const draft = estimate.data

  if (!frontier.data?.food_photos) return null
  return (
    <section aria-label={`Food photo for ${person}`} className="space-y-2">
      {!draft && (
        <label className={`${quietButton} inline-flex cursor-pointer items-center gap-1.5`}>
          <Camera className="size-4" aria-hidden="true" />
          {estimate.isPending ? 'Looking at the photo…' : 'Add a food photo'}
          <input
            type="file"
            accept="image/*"
            capture="environment"
            className="sr-only"
            aria-label={`Food photo for ${person}`}
            disabled={estimate.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) estimate.mutate(file)
              e.target.value = ''
            }}
          />
        </label>
      )}
      {estimate.isError && (
        <p role="alert" className="text-rose-800">
          {estimate.error.message}
        </p>
      )}
      {draft && <FoodEstimate key={draft.id} draft={draft} onDone={() => estimate.reset()} />}
    </section>
  )
}
