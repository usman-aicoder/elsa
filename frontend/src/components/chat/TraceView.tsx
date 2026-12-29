import type { CommandResponse } from '../../api/client'

type Trace = CommandResponse['trace']

const json = (v: unknown) => JSON.stringify(v)

/** Every step from the sentence to the answer, folded away under the reply. */
export default function TraceView({ trace, latencyMs }: { trace: Trace; latencyMs: number }) {
  const rows: [string, string][] = []
  if (trace.guard) {
    rows.push(['Guard', `refused before Needle (${trace.guard})`])
  } else {
    const conf = trace.confidence == null ? '–' : trace.confidence.toFixed(2)
    rows.push(['Needle', `confidence ${conf} · ${latencyMs} ms`])
    const calls = trace.needle_calls.length
      ? trace.needle_calls.map((c) => `${c.name} ${json(c.arguments)}`).join('\n')
      : 'no call'
    rows.push(['Needle said', calls])
    if (trace.reasoning) rows.push(['Reasoning', String(trace.reasoning)])
    if (trace.ungrounded.length || trace.negation) {
      rows.push(['Validation', `ungrounded ${json(trace.ungrounded)} · negation ${trace.negation}`])
    }
    const p = trace.policy
    rows.push([
      'Rules',
      `refuse below ${p.refuse_below} · reads run from ${p.read_auto_at} · notes save from ${p.note_auto_at}`,
    ])
  }
  for (const f of trace.fixes) {
    rows.push(['Put back', `${f.tool}.${f.arg}: ${json(f.before)} → ${json(f.after)}`])
  }
  for (const d of trace.decisions) {
    const args = Object.keys(d.args).length ? ` ${json(d.args)}` : ''
    rows.push(['Decision', `${d.action} ${d.tool ?? ''}${args} (${d.reason})`])
  }

  return (
    <details className="text-xs text-slate-500">
      <summary className="cursor-pointer select-none hover:text-slate-700">
        How Elsa decided
      </summary>
      <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 rounded bg-slate-50 p-2">
        {rows.map(([k, v], i) => (
          <div key={i} className="contents">
            <dt className="font-medium text-slate-600">{k}</dt>
            <dd className="min-w-0 whitespace-pre-wrap break-words font-mono">{v}</dd>
          </div>
        ))}
      </dl>
    </details>
  )
}
