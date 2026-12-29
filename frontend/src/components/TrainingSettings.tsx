import { useQuery } from '@tanstack/react-query'
import { getJson } from '../api/client'
import type { components } from '../api/schema'
import { Section } from './ui/controls'

type Counts = components['schemas']['TrainingCounts']

/** How many examples are kept on the Pi for teaching a local model later (a LoRA for Qwen).
 * Nothing trains yet, and nothing is sent anywhere. */
export default function TrainingSettings() {
  const counts = useQuery({
    queryKey: ['training'],
    queryFn: () => getJson<Counts>('/api/command/training'),
  })
  const c = counts.data
  return (
    <Section
      title="Teaching Elsa"
      description="Every question, what Elsa chose and how it ended (Yes, Cancel, or your 👍 / 👎) is kept on the Pi, to train Elsa's own model later. Nothing is sent anywhere, and what an email says is never kept."
    >
      {c ? (
        <p className="text-sm text-slate-700">
          {c.examples} questions kept, {c.answers} with their answers · {c.good} 👍 · {c.bad} 👎 ·{' '}
          {c.outcomes} cards answered
        </p>
      ) : (
        <p className="text-sm text-slate-500">
          {counts.isError ? 'Could not read the count.' : 'Counting…'}
        </p>
      )}
      <p className="text-xs text-slate-500">
        To write training files: on the Pi, run <code>python scripts/export_training.py</code> in
        Elsa’s backend folder.
      </p>
    </Section>
  )
}
