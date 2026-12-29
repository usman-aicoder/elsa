import { Mail } from 'lucide-react'
import { Link } from 'react-router'
import { useMail } from '../hooks/useGoogle'
import MailList from './MailList'
import Tile, { Empty } from './Tile'

/** Unread Gmail, from the copy on the Pi (Settings → Google). */
export default function MailTile() {
  const mail = useMail()
  const m = mail.data
  const badge =
    m?.connected && m.unread > 0 ? (
      <span className="rounded-full bg-sky-500/10 px-2 py-0.5 text-xs font-medium text-sky-800">
        {m.unread} unread
      </span>
    ) : undefined
  return (
    <Tile title="Mail" icon={Mail} badge={badge}>
      {!m || !m.connected ? (
        <Empty>
          Gmail is not connected.{' '}
          <Link className="underline" to="/settings">
            Connect it in Settings.
          </Link>
        </Empty>
      ) : m.items.length === 0 ? (
        <Empty>No unread mail.</Empty>
      ) : (
        <MailList items={m.items} />
      )}
    </Tile>
  )
}
