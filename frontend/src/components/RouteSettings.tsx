import { useEffect, useState, type FormEvent } from 'react'
import { inputClass, primaryButton, quietButton } from '../forms/FormParts'
import { useRouteSettings, useSaveHome } from '../hooks/useRoutes'
import { Section } from './ui/controls'

/** Settings → Routes: where home is, so "how do I get to Odenplan?" knows where to start. */
export default function RouteSettings() {
  const settings = useRouteSettings()
  const save = useSaveHome()
  const [home, setHome] = useState('')

  useEffect(() => {
    if (settings.data) setHome(settings.data.home)
  }, [settings.data])

  if (settings.isError && /not found/i.test(settings.error.message)) return null // an older Pi

  function submit(ev: FormEvent) {
    ev.preventDefault()
    save.mutate(home.trim())
  }

  return (
    <Section
      title="Routes"
      description={
        <>
          Ask &ldquo;next bus to Odenplan&rdquo;, &ldquo;how do I get to the dentist?&rdquo; or
          &ldquo;how can we get to Skansen by 11&rdquo;. Elsa asks SL&rsquo;s journey planner
          (Stockholm, live times, no key needed) and shows up to three ways; pick one for the steps
          and a reminder to leave. A calendar event with a place works as the destination, and its
          start is when to be there. Routes start from home, or from a location you share in
          Telegram (for an hour). What goes to SL: the start, the destination and the time.
        </>
      }
    >
      <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
        <label className="block min-w-64 flex-1 text-sm">
          Home (street and number, or a stop nearby)
          <input
            className={`${inputClass} mt-1 w-full`}
            value={home}
            onChange={(e) => setHome(e.target.value)}
            placeholder="Karlbergsvägen 3A"
          />
        </label>
        <button className={primaryButton} disabled={save.isPending}>
          {save.isPending ? 'Checking with SL…' : 'Save home'}
        </button>
        {settings.data?.home && (
          <button
            type="button"
            className={quietButton}
            onClick={() => {
              setHome('')
              save.mutate('')
            }}
          >
            Clear
          </button>
        )}
      </form>
      {save.isError && (
        <p role="alert" className="mt-2 text-sm text-rose-800">
          {save.error.message}
        </p>
      )}
      {save.isSuccess && (
        <p role="status" className="mt-2 text-sm text-emerald-800">
          {save.data.home ? `Saved: routes start from ${save.data.home}.` : 'Home cleared.'}
        </p>
      )}
    </Section>
  )
}
