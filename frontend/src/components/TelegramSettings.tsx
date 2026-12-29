import { useState, type FormEvent } from 'react'
import type { TelegramBot } from '../api/client'
import {
  useAddTelegramBot,
  useRemoveTelegramBot,
  useTelegram,
  useTelegramOptions,
  useTelegramPairing,
  useTelegramTest,
  useTelegramUnpair,
} from '../hooks/useTelegram'
import { inputClass, primaryButton } from '../forms/FormParts'
import { useProfile } from '../hooks/useProfile'
import { Section, Switch } from './ui/controls'

const quietButton =
  'rounded-full border border-slate-900/10 px-4 py-1.5 text-sm hover:bg-slate-900/5 disabled:opacity-50'
const dangerButton =
  'rounded-full px-4 py-1.5 text-sm text-rose-700 hover:bg-rose-50 disabled:opacity-50'

function minutes(seconds: number) {
  return `${Math.max(1, Math.ceil(seconds / 60))} min`
}

/** One bot: its name, its people, and a pairing code for one more person of this bot. */
function BotCard({ bot }: { bot: TelegramBot }) {
  const remove = useRemoveTelegramBot()
  const pairing = useTelegramPairing()
  const unpair = useTelegramUnpair()
  const options = useTelegramOptions()
  const test = useTelegramTest()
  const profile = useProfile()
  const family = (profile.data?.profile.family ?? []).map((m) => m.name).filter(Boolean)
  const error = remove.error ?? pairing.error ?? unpair.error ?? options.error
  const who = (name: string) => name || 'this chat'

  return (
    <article
      aria-label={`Bot @${bot.bot_username ?? bot.id}`}
      className="space-y-3 rounded-2xl border border-slate-900/10 p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm">
          Bot: <span className="font-medium">@{bot.bot_username ?? '…'}</span>
          {bot.running ? ' · listening' : ' · not listening'}
        </p>
        <button
          type="button"
          onClick={() =>
            confirm(`Remove @${bot.bot_username}? Its people are disconnected.`) &&
            remove.mutate(bot.id)
          }
          disabled={remove.isPending}
          className={dangerButton}
          aria-label={`Remove the bot @${bot.bot_username ?? bot.id}`}
        >
          Remove the bot
        </button>
      </div>
      {bot.error && (
        <p role="alert" className="text-sm text-amber-800">
          {bot.error}
        </p>
      )}

      {bot.paired && (
        <ul className="divide-y divide-slate-900/10" aria-label={`People of @${bot.bot_username}`}>
          {bot.chats.map((c) => (
            <li key={c.id} className="space-y-1 py-3 first:pt-0">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm">
                  <span className="font-medium">{c.name || 'Someone'}</span> ✓ connected
                </p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => test.mutate({ botId: bot.id, chatId: c.id })}
                    disabled={test.isPending}
                    className={quietButton}
                    aria-label={`Send a test message to ${who(c.name)}`}
                  >
                    Send a test
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      unpair.mutate(
                        { botId: bot.id, chatId: c.id },
                        { onSuccess: () => test.reset() },
                      )
                    }
                    disabled={unpair.isPending}
                    className={dangerButton}
                    aria-label={`Disconnect ${who(c.name)}`}
                  >
                    Disconnect
                  </button>
                </div>
              </div>
              <Switch
                label={`Morning briefing for ${who(c.name)}`}
                checked={c.notify_briefing}
                onChange={(on) =>
                  options.mutate({
                    botId: bot.id,
                    chatId: c.id,
                    notify_briefing: on,
                    notify_reminders: c.notify_reminders,
                  })
                }
              />
              <Switch
                label={`Reminders for ${who(c.name)}`}
                hint="When a reminder with a time falls due, with a Done button."
                checked={c.notify_reminders}
                onChange={(on) =>
                  options.mutate({
                    botId: bot.id,
                    chatId: c.id,
                    notify_briefing: c.notify_briefing,
                    notify_reminders: on,
                  })
                }
              />
              <Switch
                label={`Gmail for ${who(c.name)}`}
                hint="May read your Gmail here and draft emails (drafts are saved in Gmail, never sent). Only for the chat of the Gmail's owner."
                checked={c.mail ?? false}
                onChange={(on) =>
                  options.mutate({
                    botId: bot.id,
                    chatId: c.id,
                    notify_briefing: c.notify_briefing,
                    notify_reminders: c.notify_reminders,
                    mail: on,
                  })
                }
              />
              <label className="flex flex-wrap items-center gap-2 text-sm">
                Who is this? (their health only, in this chat)
                <select
                  className={inputClass}
                  value={c.person ?? ''}
                  aria-label={`Family member for ${who(c.name)}`}
                  onChange={(e) =>
                    options.mutate({
                      botId: bot.id,
                      chatId: c.id,
                      notify_briefing: c.notify_briefing,
                      notify_reminders: c.notify_reminders,
                      person: e.target.value,
                    })
                  }
                >
                  <option value="">Not chosen</option>
                  {family.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
            </li>
          ))}
        </ul>
      )}

      <div className="space-y-2">
        <p className="text-sm text-slate-700">
          {bot.paired
            ? 'Add another person to this bot: they open it in their own Telegram and send the code.'
            : 'Now connect the chat, so only that person can talk to Elsa through this bot.'}
        </p>
        {bot.pairing_code ? (
          <div className="rounded-2xl bg-slate-900/5 p-3 text-sm">
            <p>
              Send this to @{bot.bot_username}, or tap the link on the phone (
              {minutes(bot.pairing_seconds_left)} left, works once):
            </p>
            <p className="mt-1 font-mono text-lg tracking-widest">/pair {bot.pairing_code}</p>
            {bot.pairing_link && (
              <a
                href={bot.pairing_link}
                target="_blank"
                rel="noreferrer"
                className="mt-1 inline-block text-sky-700 underline"
              >
                Open the chat in Telegram
              </a>
            )}
          </div>
        ) : bot.chats.length < bot.max_chats ? (
          <button
            type="button"
            onClick={() => pairing.mutate(bot.id)}
            disabled={pairing.isPending}
            className={primaryButton}
          >
            {bot.paired ? 'Add another person' : 'Get a pairing code'}
          </button>
        ) : (
          <p className="text-sm text-slate-600">Up to {bot.max_chats} people can use one bot.</p>
        )}
      </div>

      {test.data && (
        <p
          role="status"
          className={`text-sm ${test.data.ok ? 'text-emerald-800' : 'text-rose-700'}`}
        >
          {test.data.ok ? '✓ ' : ''}
          {test.data.message}
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-rose-700">
          {error.message}
        </p>
      )}
    </article>
  )
}

/** Settings → Telegram: each person can have their own bot and talk to Elsa separately. */
export default function TelegramSettings() {
  const status = useTelegram()
  const add = useAddTelegramBot()
  const [token, setToken] = useState('')
  const s = status.data

  if (status.isError && /not found/i.test(status.error.message)) return null // an older Pi

  function submit(ev: FormEvent) {
    ev.preventDefault()
    if (!token.trim()) return
    add.mutate(token.trim(), { onSuccess: () => setToken('') })
  }

  const bots = s?.bots ?? []
  const full = s ? bots.length >= s.max_bots : false

  return (
    <Section
      title="Telegram"
      description={
        <>
          Write to Elsa from Telegram, and get the morning briefing and reminders there. Every
          person can have their own bot: each bot has its own token, its own pairing code and its
          own chats, and they work independently. It works away from home too. Your messages and her
          answers pass through Telegram&rsquo;s servers, so they leave your home network (phone
          numbers and notes in Circles never do). Tokens are kept on the Pi in{' '}
          <code>secrets.json</code>. Everyone sees and adds to the same calendar, reminders,
          expenses and notes, like the people using this app. Saving, changing or deleting anything
          comes back as Yes / Cancel buttons first, naming the exact item.
        </>
      }
    >
      {bots.map((b) => (
        <BotCard key={b.id} bot={b} />
      ))}

      {!full && (
        <>
          {bots.length === 0 && (
            <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-700">
              <li>
                In Telegram, open <strong>@BotFather</strong>, send <code>/newbot</code> and follow
                the steps.
              </li>
              <li>Copy the token it gives you (like 123456789:AAH…) and paste it here.</li>
            </ol>
          )}
          <form onSubmit={submit} className="flex flex-wrap gap-2">
            <input
              type="password"
              aria-label={bots.length ? 'Token of another Telegram bot' : 'Telegram bot token'}
              autoComplete="off"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="123456789:AAH…"
              className={`${inputClass} min-w-0 flex-1 font-mono`}
            />
            <button
              type="submit"
              disabled={!token.trim() || add.isPending}
              className={primaryButton}
            >
              {add.isPending ? 'Checking…' : bots.length ? 'Add another bot' : 'Connect bot'}
            </button>
          </form>
          {bots.length > 0 && (
            <p className="text-xs text-slate-600">
              Another person makes their own bot with @BotFather (<code>/newbot</code>) and gives
              you its token. Then press &ldquo;Get a pairing code&rdquo; on that bot.
            </p>
          )}
        </>
      )}
      {full && s && (
        <p className="text-sm text-slate-600">Up to {s.max_bots} bots can be connected.</p>
      )}
      {(add.error ?? status.error) && (
        <p role="alert" className="text-sm text-rose-700">
          {(add.error ?? status.error)?.message}
        </p>
      )}
    </Section>
  )
}
