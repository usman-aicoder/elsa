import type { CommandResult } from '../../api/client'
import { eventTime, money, shortDate } from '../../format'
import { Link } from 'react-router'
import MailList from '../MailList'
import NewsList from '../NewsList'
import FoodEstimate from '../FoodEstimate'
import GuideView from './GuideView'
import RouteView from './RouteView'
import SearchAnswer from './SearchAnswer'
import StreamedAnswer from './StreamedAnswer'

const none = () => {}

/** The answer to a read command, shown inline under the question. `onAsk` / `onFill`: the
 * guide's buttons send a sentence, or put one in the box. `commandId`: the command it answers,
 * so the Pi keeps a written answer with it (for training a local model later). */
export default function ResultView({
  id,
  result,
  onAsk = none,
  onFill = none,
  commandId,
}: {
  id: string
  result: CommandResult
  onAsk?: (text: string) => void
  onFill?: (text: string) => void
  commandId?: string
}) {
  const { events, summary, weather, message, currency, news, mail, grocery, ask, search } = result
  const { email, routes, guide, food } = result
  if (guide) return <GuideView guide={guide} onAsk={onAsk} onFill={onFill} />
  if (food)
    return (
      <div className="space-y-1 text-sm">
        <p className="font-medium">{result.title}</p>
        <FoodEstimate draft={food} />
      </div>
    )
  if (ask) return <StreamedAnswer id={id} question={ask} commandId={commandId} />
  if (search) return <SearchAnswer id={id} query={search} />
  return (
    <div className="text-sm">
      <p className="font-medium">{result.title}</p>
      {events &&
        (events.length === 0 ? (
          <p className="text-slate-500">No events.</p>
        ) : (
          <ul className="mt-1 space-y-0.5">
            {events.map((e) => (
              <li key={e.id}>
                <span className="text-slate-500">
                  {shortDate(e.date)} · {eventTime(e)}
                </span>{' '}
                {e.title}
                {e.place && <span className="text-slate-500"> · {e.place}</span>}
              </li>
            ))}
          </ul>
        ))}
      {summary && currency && (
        <div className="mt-1">
          <p className="text-lg font-semibold tabular-nums">{money(summary.total, currency)}</p>
          {summary.by_category.length > 1 && (
            <ul className="text-slate-600">
              {summary.by_category.map((c) => (
                <li key={c.category} className="capitalize">
                  {c.category}: {money(c.total, currency)}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {weather && (
        <p className="mt-1">
          {Math.round(weather.current.temperature_c)}° {weather.current.description} in{' '}
          {weather.location}
          {weather.daily[0] &&
            ` · high ${Math.round(weather.daily[0].max_c)}°, low ${Math.round(weather.daily[0].min_c)}°`}
        </p>
      )}
      {news && news.length > 0 && (
        <div className="mt-1">
          <NewsList items={news} />
        </div>
      )}
      {mail && (
        <div className="mt-1">
          <p className="text-slate-600">
            {mail.unread === 0 ? 'No unread mail.' : `${mail.unread} unread.`}
          </p>
          {mail.items.length > 0 && <MailList items={mail.items.slice(0, 5)} />}
        </div>
      )}
      {routes && <RouteView routes={routes} />}
      {email && (
        <div className="mt-1 space-y-1">
          <p>
            <span className="font-medium">{email.subject}</span>
            <span className="text-slate-500">
              {' '}
              · {email.sender}
              {email.address && email.address !== email.sender && ` <${email.address}>`}
              {email.at && ` · ${shortDate(email.at.slice(0, 10))} ${email.at.slice(11, 16)}`}
            </span>
          </p>
          <p className="max-h-80 overflow-y-auto whitespace-pre-wrap rounded-lg bg-slate-900/[0.03] p-2">
            {email.text || '(no text)'}
          </p>
          {email.cut && (
            <p className="text-xs text-slate-500">Shortened: open Gmail for the rest.</p>
          )}
        </div>
      )}
      {grocery && (
        <div className="mt-1 space-y-1">
          {grocery.items.filter((i) => i.status === 'open').length === 0 ? (
            <p className="text-slate-500">Your shopping list is empty.</p>
          ) : (
            <ul aria-label="Shopping list">
              {grocery.items
                .filter((i) => i.status === 'open')
                .map((i) => (
                  <li key={i.id}>
                    {i.name}
                    {Number(i.qty) !== 1 && (
                      <span className="text-slate-500"> × {Number(i.qty)}</span>
                    )}
                  </li>
                ))}
            </ul>
          )}
          {grocery.suggestions.length > 0 && (
            <>
              <p className="font-medium">Suggested for this week</p>
              <ul aria-label="Suggestions">
                {grocery.suggestions.map((s) => (
                  <li key={s.name}>
                    {s.name}
                    {Number(s.qty) !== 1 && (
                      <span className="text-slate-500"> × {Number(s.qty)}</span>
                    )}
                    <span className="text-slate-500"> · {s.note}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          <p className="text-xs text-slate-500">{grocery.info.message}</p>
          <Link to="/groceries" className="text-sky-800 underline">
            Open Groceries
          </Link>
        </div>
      )}
      {message && <p className="mt-1 text-slate-600">{message}</p>}
    </div>
  )
}
