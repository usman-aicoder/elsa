import type { MailItem } from '../api/client'

/** The newest unread messages: who, what, and the first words. */
export default function MailList({ items }: { items: MailItem[] }) {
  return (
    <ul className="space-y-2 text-sm">
      {items.map((m) => (
        <li key={m.id} className="min-w-0">
          <p className="truncate">
            <span className="font-medium text-slate-900">{m.sender}</span>
            <span className="text-slate-500"> · {m.subject}</span>
          </p>
          {m.snippet && <p className="truncate text-xs text-slate-500">{m.snippet}</p>}
        </li>
      ))}
    </ul>
  )
}
