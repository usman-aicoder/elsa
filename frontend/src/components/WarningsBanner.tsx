import type { ParseWarning } from '../api/client'

export default function WarningsBanner({ warnings }: { warnings: ParseWarning[] }) {
  if (warnings.length === 0) return null
  const n = warnings.length
  return (
    <details role="alert" className="mb-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
      <summary className="cursor-pointer font-medium">
        {n} {n === 1 ? 'line' : 'lines'} in your data files could not be read
      </summary>
      <ul className="mt-2 space-y-1">
        {warnings.map((w) => (
          <li key={`${w.file}:${w.line_no}`}>
            <span className="font-mono">
              {w.file}:{w.line_no}
            </span>{' '}
            — {w.reason}
            <code className="block truncate text-xs text-amber-800">{w.text}</code>
          </li>
        ))}
      </ul>
    </details>
  )
}
