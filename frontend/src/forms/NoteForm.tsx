import { useState, type FormEvent } from 'react'
import type { NoteIn } from '../api/client'
import { useSubmit } from '../hooks/useSubmit'
import { Field, FormActions, inputClass } from './FormParts'
import { validateNote, type Errors } from './validate'

type Props = {
  onSave: (body: NoteIn) => Promise<unknown>
  draft?: { text?: string }
  onCancel?: () => void
}

export default function NoteForm({ onSave, draft, onCancel }: Props) {
  const [text, setText] = useState(draft?.text ?? '')
  const [errors, setErrors] = useState<Errors>({})
  const { saving, error, run } = useSubmit()

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    const found = validateNote({ text })
    setErrors(found)
    if (Object.keys(found).length > 0) return
    if (await run(() => onSave({ text: text.trim() }))) setText('')
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label={draft ? 'Save note' : 'Add note'}
      className="grid gap-3"
    >
      <Field label="Something to remember" error={errors.text}>
        <textarea
          rows={2}
          className={inputClass}
          value={text}
          aria-invalid={!!errors.text}
          onChange={(e) => setText(e.target.value.replace(/\n/g, ' '))}
        />
      </Field>
      <FormActions
        saving={saving}
        error={error}
        onCancel={onCancel}
        label={draft ? 'Save' : 'Add note'}
      />
    </form>
  )
}
