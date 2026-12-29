import { ArrowLeft, ArrowRight, Lightbulb, Play } from 'lucide-react'
import { Link } from 'react-router'
import type { Guide } from '../../api/client'

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

const chip =
  'flex items-center gap-1.5 rounded-full border border-slate-900/10 bg-white/60 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-sky-500/40 hover:bg-white/90 hover:text-sky-800'

/** What Elsa can do: the welcome ("hi Elsa") with a button per topic, or one topic
 * ("expenses") with sentences to copy, questions to try at once, and tips. `onAsk` sends a
 * sentence; `onFill` puts one in the box to finish (an example that saves needs your details). */
export default function GuideView({
  guide,
  onAsk,
  onFill,
}: {
  guide: Guide
  onAsk: (text: string) => void
  onFill: (text: string) => void
}) {
  const t = guide.topic
  if (!t) {
    return (
      <div className="text-sm">
        <p className="font-display text-base text-slate-900">{guide.greeting}</p>
        <ul aria-label="Topics" className="mt-3 grid gap-2 @md:grid-cols-2">
          {guide.topics.map((x) => (
            <li key={x.key}>
              <button
                type="button"
                onClick={() => onAsk(x.key)}
                className="group flex w-full items-start gap-3 rounded-2xl border border-slate-900/5 bg-white/50 p-3 text-left transition hover:border-sky-500/30 hover:bg-white/90"
              >
                <span className="text-xl leading-none" aria-hidden="true">
                  {x.icon}
                </span>
                <span className="min-w-0">
                  <span className="block font-medium text-slate-900 group-hover:text-sky-800">
                    {x.name}
                  </span>
                  <span className="block text-xs leading-snug text-slate-600">{x.what}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-slate-500">
          Or just write to me in your own words. “help” brings this back.
        </p>
      </div>
    )
  }
  return (
    <div className="text-sm" aria-label={`${t.name} guide`} role="group">
      <p className="font-display text-base text-slate-900">
        <span aria-hidden="true">{t.icon}</span> {t.name}
      </p>
      <p className="text-slate-600">{t.what}</p>
      {t.tries.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {t.tries.map((q) => (
            <button key={q} type="button" onClick={() => onAsk(q)} className={chip}>
              <Play className="size-3" aria-hidden="true" />
              {cap(q)}
            </button>
          ))}
        </div>
      )}
      <p className="mt-3 font-medium text-slate-800">Try saying</p>
      <ul aria-label="Examples" className="mt-1 space-y-1">
        {t.say.map((s) => (
          <li key={s}>
            <button
              type="button"
              onClick={() => onFill(s.replace(/\s*…$/, ' '))}
              title="Put it in the box to change and send"
              className="rounded-lg px-1 text-left text-slate-700 hover:bg-sky-500/10 hover:text-sky-800"
            >
              “{s}”
            </button>
          </li>
        ))}
      </ul>
      {t.tips.length > 0 && (
        <ul aria-label="Tips" className="mt-3 space-y-1.5">
          {t.tips.map((tip) => (
            <li key={tip} className="flex gap-2 text-slate-600">
              <Lightbulb className="mt-0.5 size-4 shrink-0 text-amber-600" aria-hidden="true" />
              {tip}
            </li>
          ))}
        </ul>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" onClick={() => onAsk('help')} className={chip}>
          <ArrowLeft className="size-3" aria-hidden="true" />
          All topics
        </button>
        {t.page && (
          <Link to={t.page} className={chip}>
            Open {t.name}
            <ArrowRight className="size-3" aria-hidden="true" />
          </Link>
        )}
      </div>
    </div>
  )
}
