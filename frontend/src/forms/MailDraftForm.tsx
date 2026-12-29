import { useState, type FormEvent } from 'react'
import type { MailDraft, MailDraftIn } from '../api/client'
import { useSubmit } from '../hooks/useSubmit'
import { Field, FormActions, inputClass } from './FormParts'

type Props = {
  draft: MailDraft
  onSave: (body: MailDraftIn) => Promise<unknown>
  onCancel?: () => void
}

const ADDRESS = /^[^@\s<>]+@[^@\s<>]+\.\w+$/

/** A draft email from chat. Saving puts it in Gmail's Drafts; it is never sent from here. */
export default function MailDraftForm({ draft, onSave, onCancel }: Props) {
  const [to, setTo] = useState(draft.to)
  const [subject, setSubject] = useState(draft.subject)
  const [body, setBody] = useState(draft.body)
  const [errors, setErrors] = useState<{ to?: string; body?: string }>({})
  const { saving, error, run } = useSubmit()

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    const found: typeof errors = {}
    if (!ADDRESS.test(to.trim())) found.to = 'Type the email address, like name@example.com.'
    if (!body.trim()) found.body = 'Write what the email should say.'
    setErrors(found)
    if (Object.keys(found).length > 0) return
    await run(() => onSave({ to: to.trim(), subject: subject.trim(), body }))
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Save email draft" className="grid gap-3">
      <Field label={draft.name ? `To (${draft.name})` : 'To'} error={errors.to}>
        <input
          type="email"
          className={inputClass}
          value={to}
          aria-invalid={!!errors.to}
          onChange={(e) => setTo(e.target.value)}
          placeholder="name@example.com"
        />
      </Field>
      <Field label="Subject">
        <input
          className={inputClass}
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
        />
      </Field>
      <Field label="Email" error={errors.body}>
        <textarea
          rows={7}
          className={inputClass}
          value={body}
          aria-invalid={!!errors.body}
          onChange={(e) => setBody(e.target.value)}
        />
      </Field>
      <p className="col-span-full text-xs text-slate-500">
        {draft.written_by === 'frontier'
          ? 'Written by the frontier model. '
          : draft.written_by === 'qwen'
            ? 'Written by Qwen on the Pi. '
            : ''}
        Saved in your Gmail drafts; open Gmail to send it.
      </p>
      <FormActions saving={saving} error={error} onCancel={onCancel} label="Save to Gmail drafts" />
    </form>
  )
}
