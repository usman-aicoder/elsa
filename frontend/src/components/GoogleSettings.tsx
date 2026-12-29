import { format, parseISO } from 'date-fns'
import { useState, type FormEvent } from 'react'
import {
  useGoogle,
  useGoogleConnect,
  useGoogleDisconnect,
  useGoogleFinish,
  useGoogleForget,
  useGoogleSendUpcoming,
  useGoogleSync,
  useSaveGoogleClient,
} from '../hooks/useGoogle'
import { inputClass, primaryButton } from '../forms/FormParts'
import { Section } from './ui/controls'

const quietButton =
  'rounded-full border border-slate-900/10 px-4 py-1.5 text-sm hover:bg-slate-900/5 disabled:opacity-50'

/** Settings → Google: show Google Calendar in Elsa, add her events to it, and read Gmail. */
export default function GoogleSettings() {
  const status = useGoogle()
  const saveClient = useSaveGoogleClient()
  const connect = useGoogleConnect()
  const finish = useGoogleFinish()
  const sync = useGoogleSync()
  const send = useGoogleSendUpcoming()
  const disconnect = useGoogleDisconnect()
  const forget = useGoogleForget()
  const [clientId, setClientId] = useState('')
  const [secret, setSecret] = useState('')
  const [calendar, setCalendar] = useState(true)
  const [gmail, setGmail] = useState(true)
  const [drafts, setDrafts] = useState(false)
  const [link, setLink] = useState<string>()
  const [pasted, setPasted] = useState('')
  const s = status.data

  if (status.isError && /not found/i.test(status.error.message)) return null // an older Pi

  const error =
    saveClient.error ??
    connect.error ??
    finish.error ??
    sync.error ??
    send.error ??
    disconnect.error ??
    forget.error ??
    status.error

  function submitClient(ev: FormEvent) {
    ev.preventDefault()
    if (!clientId.trim() || !secret.trim()) return
    saveClient.mutate(
      { client_id: clientId.trim(), client_secret: secret.trim() },
      {
        onSuccess: () => {
          setClientId('')
          setSecret('')
        },
      },
    )
  }

  function startConnect(want = { calendar, gmail, drafts: gmail && drafts }) {
    connect.mutate(want, {
      onSuccess: (r) => {
        setLink(r.auth_url)
        window.open(r.auth_url, '_blank', 'noopener')
      },
    })
  }

  function submitPaste(ev: FormEvent) {
    ev.preventDefault()
    if (!pasted.trim()) return
    finish.mutate(pasted.trim(), {
      onSuccess: () => {
        setPasted('')
        setLink(undefined)
      },
    })
  }

  const pasteForm = link && (
    <form onSubmit={submitPaste} className="space-y-2 rounded-2xl bg-slate-900/[0.04] p-3">
      <p className="text-sm text-slate-700">
        Google opened in a new tab (
        <a className="underline" href={link} target="_blank" rel="noopener noreferrer">
          open it again
        </a>
        ). Sign in and allow access. The next page will say it <b>cannot be reached</b>; that is
        expected. Copy its whole address from the address bar (it starts with{' '}
        <code>{s?.redirect}?state=</code>) and paste it here:
      </p>
      <textarea
        className={`${inputClass} w-full`}
        rows={3}
        value={pasted}
        onChange={(e) => setPasted(e.target.value)}
        aria-label="Address from Google"
      />
      <button className={primaryButton} disabled={finish.isPending}>
        Finish
      </button>
    </form>
  )

  return (
    <Section
      title="Google"
      description={
        <>
          One calendar in both places. Google Calendar shows in Elsa, and the events and reminders
          you save here are added to Google too (a reminder becomes an event with a pop-up at its
          time). Changing or deleting one in Elsa, or from chat, changes it in Google as well; that
          includes events made in Google, except repeating or several-day ones. Elsa also reads your
          Gmail (the unread list, and one email when you ask for it) and, if you allow drafts, saves
          drafts you confirm; it never sends, deletes or changes mail. The sign-in and the secret
          stay on the Pi in <code>secrets.json</code>; your mail stays on the Pi, except that a
          draft&rsquo;s words are written by the frontier model when it is switched on for answers.
          Calendar items sent to Google leave your home network.
        </>
      }
    >
      {s && !s.client_set && (
        <form onSubmit={submitClient} className="space-y-3">
          <details className="text-sm text-slate-700">
            <summary className="cursor-pointer font-medium">
              How to get a client ID (one time, about 5 minutes)
            </summary>
            <ol className="mt-2 list-decimal space-y-1 pl-5">
              <li>
                In <b>console.cloud.google.com</b> create a project, then under{' '}
                <b>APIs &amp; Services → Library</b> turn on the <b>Google Calendar API</b> and the{' '}
                <b>Gmail API</b>.
              </li>
              <li>
                <b>OAuth consent screen</b>: user type External, add your own Google address as a
                test user, then press <b>Publish app</b> (otherwise Google ends the sign-in every 7
                days). Google warns the app is unverified; that is fine, it is yours.
              </li>
              <li>
                <b>Credentials → Create credentials → OAuth client ID</b>, type <b>Desktop app</b>.
                Copy the client ID and the client secret here.
              </li>
            </ol>
          </details>
          <label className="block text-sm">
            Client ID
            <input
              className={`${inputClass} mt-1 w-full`}
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
              placeholder="123456-abc.apps.googleusercontent.com"
              autoComplete="off"
            />
          </label>
          <label className="block text-sm">
            Client secret
            <input
              className={`${inputClass} mt-1 w-full`}
              type="password"
              value={secret}
              onChange={(e) => setSecret(e.target.value)}
              autoComplete="off"
            />
          </label>
          <button className={primaryButton} disabled={saveClient.isPending}>
            Save
          </button>
        </form>
      )}

      {s?.client_set && !s.connected && (
        <div className="space-y-3">
          <p className="text-sm text-slate-700">
            Client ID saved (…{s.client_id_tail}). Choose what Elsa may use:
          </p>
          <div className="flex flex-wrap gap-4 text-sm">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={calendar}
                onChange={(e) => setCalendar(e.target.checked)}
              />
              Calendar (show, and add events)
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={gmail} onChange={(e) => setGmail(e.target.checked)} />
              Gmail (read)
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={gmail && drafts}
                disabled={!gmail}
                onChange={(e) => setDrafts(e.target.checked)}
              />
              Gmail drafts (Elsa saves drafts; you send them)
            </label>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              className={primaryButton}
              onClick={() => startConnect()}
              disabled={connect.isPending || (!calendar && !gmail)}
            >
              Connect Google
            </button>
            <button
              className={quietButton}
              onClick={() => confirm('Remove the saved client ID and secret?') && forget.mutate()}
            >
              Remove client
            </button>
          </div>
          {link && pasteForm}
        </div>
      )}

      {s?.connected && (
        <div className="space-y-3">
          <p className="text-sm">
            Connected{s.email ? ` as ${s.email}` : ''}:{' '}
            {[s.calendar && 'Calendar', s.gmail && 'Gmail', s.drafts && 'Gmail drafts']
              .filter(Boolean)
              .join(', ')}
            .
          </p>
          {s.gmail && !s.drafts && (
            <p className="text-sm text-slate-600">
              To let Elsa draft emails (&ldquo;draft an email to Lina saying &hellip;&rdquo;), allow
              Gmail drafts. Google asks once more. Drafts are saved in Gmail and never sent by Elsa.{' '}
              <button
                className="underline"
                onClick={() => startConnect({ calendar: s.calendar, gmail: true, drafts: true })}
                disabled={connect.isPending}
              >
                Allow Gmail drafts
              </button>
            </p>
          )}
          {link && pasteForm}
          <p className="text-sm text-slate-600">
            {s.calendar &&
              `${s.google_events} Google event${s.google_events === 1 ? '' : 's'} in the coming year. `}
            {s.waiting_to_add > 0 && `${s.waiting_to_add} waiting to be added to Google. `}
            {s.last_sync ? `Last updated ${format(parseISO(s.last_sync), 'd MMM HH:mm')}.` : ''}
          </p>
          <div className="flex flex-wrap gap-2">
            <button className={quietButton} onClick={() => sync.mutate()} disabled={sync.isPending}>
              {sync.isPending ? 'Updating…' : 'Update now'}
            </button>
            {s.calendar && (
              <button
                className={quietButton}
                onClick={() =>
                  confirm(
                    'Add the upcoming events and every reminder that are only in Elsa to your Google Calendar? Nothing already in Google changes.',
                  ) && send.mutate()
                }
                disabled={send.isPending}
              >
                {send.isPending ? 'Sending…' : 'Send upcoming to Google'}
              </button>
            )}
            <button
              className={quietButton}
              onClick={() =>
                confirm(
                  'Disconnect Google? Its events and mail leave Elsa; nothing in Google changes.',
                ) && disconnect.mutate()
              }
            >
              Disconnect
            </button>
          </div>
        </div>
      )}

      {send.data && (
        <p role="status" className="text-sm text-emerald-800">
          {send.data.queued === 0
            ? 'Everything is already in Google.'
            : `Sent ${send.data.queued} ${send.data.queued === 1 ? 'item' : 'items'} to Google.`}
        </p>
      )}

      {(s?.error || error) && (
        <p role="alert" className="text-sm text-red-700">
          {s?.error ?? (error as Error).message}
        </p>
      )}
    </Section>
  )
}
