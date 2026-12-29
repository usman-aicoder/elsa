import { useState, type FormEvent } from 'react'
import {
  useFrontier,
  useRemoveFrontier,
  useSaveFrontier,
  useTestFrontier,
} from '../hooks/useFrontier'
import { inputClass, primaryButton } from '../forms/FormParts'
import { Section, Switch } from './ui/controls'

const quietButton =
  'rounded-full border border-slate-900/10 px-4 py-1.5 text-sm hover:bg-slate-900/5 disabled:opacity-50'
const dangerButton =
  'rounded-full px-4 py-1.5 text-sm text-rose-700 hover:bg-rose-50 disabled:opacity-50'

/** Settings → Frontier model: an optional, bigger model for when the small local ones fall short. */
export default function FrontierSettings() {
  const status = useFrontier()
  const save = useSaveFrontier()
  const remove = useRemoveFrontier()
  const test = useTestFrontier()
  const [provider, setProvider] = useState<string>()
  const [model, setModel] = useState<string>()
  const [key, setKey] = useState('')
  const s = status.data

  if (status.isError && /not found/i.test(status.error.message)) return null // an older Pi
  if (!s) return null

  const chosen = provider ?? s.provider
  const defaults = s.providers.find((p) => p.id === chosen)?.default_model ?? ''
  const shownModel = model ?? (chosen === s.provider ? s.model : defaults)

  function apply(
    extra: {
      commands?: boolean
      answers?: boolean
      receipts?: boolean
      food_photos?: boolean
      food_plan?: boolean
    } = {},
    withKey = false,
  ) {
    save.mutate(
      {
        provider: chosen,
        model: shownModel.trim(),
        key: withKey && key.trim() ? key.trim() : undefined,
        commands: extra.commands ?? s!.commands,
        answers: extra.answers ?? s!.answers,
        receipts: extra.receipts ?? s!.receipts,
        food_photos: extra.food_photos ?? s!.food_photos ?? false,
        food_plan: extra.food_plan ?? s!.food_plan ?? false,
      },
      { onSuccess: () => withKey && setKey('') },
    )
  }

  function submit(ev: FormEvent) {
    ev.preventDefault()
    if (!key.trim() && !s!.key_set) return
    apply({}, true)
  }

  const error = save.error ?? remove.error

  return (
    <Section
      title="Frontier model (optional)"
      description={
        <>
          The small models on the Pi sometimes miss. Add an API key for a bigger model, and choose
          what it helps with. It only ever proposes: saving, changing and deleting still come back
          as Yes / Cancel cards. Everything you let it help with is sent to the provider over the
          internet, so it leaves your home network. All switches start off. A switch that is on
          means that model is used, not the Pi&rsquo;s own; if it can&rsquo;t be reached you are
          told why. Switch it off to use the Pi&rsquo;s models again. The key is kept on the Pi in{' '}
          <code>secrets.json</code>.
        </>
      }
    >
      <form onSubmit={submit} className="space-y-2">
        <div className="flex flex-wrap gap-2">
          <select
            aria-label="Provider"
            value={chosen}
            onChange={(e) => {
              setProvider(e.target.value)
              setModel(undefined)
            }}
            className={inputClass}
          >
            {s.providers.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>
          <input
            aria-label="Model"
            value={shownModel}
            onChange={(e) => setModel(e.target.value)}
            className={`${inputClass} min-w-0 flex-1 font-mono`}
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            type="password"
            aria-label={s.key_set ? 'New API key' : 'API key'}
            autoComplete="off"
            value={key}
            onChange={(e) => setKey(e.target.value)}
            placeholder={
              s.key_set ? `Saved key ending ${s.key_last4}; paste to replace` : 'API key'
            }
            className={`${inputClass} min-w-0 flex-1 font-mono`}
          />
          <button
            type="submit"
            disabled={save.isPending || (!key.trim() && !s.key_set)}
            className={primaryButton}
          >
            {s.key_set ? 'Save' : 'Save key'}
          </button>
        </div>
      </form>

      {s.key_set && (
        <>
          <Switch
            label="Understand my sentences with it"
            hint="Chat, voice and Telegram: everything you write or say is sent to it to work out what you want, however you say it. It only proposes: Elsa's code checks it, and anything that saves still asks Yes or Cancel. With no internet, Elsa's own rules answer."
            checked={s.commands}
            onChange={(on) => apply({ commands: on })}
          />
          <Switch
            label="Answer my questions with it"
            hint="Also sends the facts the answer needs: your calendar, reminders, spending and notes (never phone numbers or Circles notes)."
            checked={s.answers}
            onChange={(on) => apply({ answers: on })}
          />
          <Switch
            label="Read my receipts with it"
            hint="Expenses → Add a receipt: the picture or PDF is sent to it, and it reads the items and prices itself. Better on crumpled or faded receipts. Off: the Pi reads receipts and nothing leaves home."
            checked={s.receipts}
            onChange={(on) => apply({ receipts: on })}
          />
          <Switch
            label="Estimate calories from food photos"
            hint="Health → Add a food photo, or a food photo sent in Telegram: the photo (made smaller, no names) is sent to it and it estimates the food and calories. You check and correct it before it is logged. The photo is not kept. Off: photos are read as receipts."
            checked={s.food_photos ?? false}
            onChange={(on) => apply({ food_photos: on })}
          />
          <Switch
            label="Let it plan the week's food"
            hint="Food → Plan with the frontier model: your dish names, the notes in your profile (like “we do not eat pork”), the family's relations and ages (no names) and the calorie goals are sent. It proposes a healthy desi and western week; nothing changes until you press Use this plan."
            checked={s.food_plan ?? false}
            onChange={(on) => apply({ food_plan: on })}
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => test.mutate()}
              disabled={test.isPending}
              className={quietButton}
            >
              {test.isPending ? 'Testing…' : 'Test the connection'}
            </button>
            <button
              type="button"
              onClick={() => confirm('Remove the key and the choices?') && remove.mutate()}
              disabled={remove.isPending}
              className={dangerButton}
            >
              Remove the key
            </button>
          </div>
        </>
      )}
      {test.data && (
        <p
          role="status"
          className={`text-sm ${test.data.ok ? 'text-emerald-800' : 'text-rose-700'}`}
        >
          {test.data.message}
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-rose-700">
          {error.message}
        </p>
      )}
    </Section>
  )
}
