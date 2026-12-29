import { format, parseISO } from 'date-fns'
import { CalendarDays, Feather, NotebookPen, StickyNote, Clock } from 'lucide-react'
import type { Note, NoteIn } from '../api/client'
import PageHeader from '../components/PageHeader'
import Tile, { Empty } from '../components/Tile'
import { Motto, StatRow } from '../components/ui/StatTile'
import { ConfirmDelete } from '../forms/FormParts'
import NoteForm from '../forms/NoteForm'
import { useCrud, useNotes } from '../hooks/useData'
import { useToday } from '../hooks/useToday'

export default function NotesPage() {
  const notes = useNotes()
  const crud = useCrud<NoteIn, Note>('notes', '/api/notes')
  const total = notes.data?.length ?? 0
  const { today } = useToday()
  const weekAgo = format(new Date(parseISO(today).getTime() - 6 * 86_400_000), 'yyyy-MM-dd')
  const created = (notes.data ?? []).map((n) => n.created.slice(0, 10)).sort()
  const latest = created.at(-1)
  const stats = [
    { label: 'Notes', value: total, icon: StickyNote, foot: 'kept on the Pi' },
    {
      label: 'This week',
      value: created.filter((d) => d >= weekAgo).length,
      icon: CalendarDays,
      foot: 'written in the last 7 days',
    },
    {
      label: 'Latest',
      value: latest ? format(parseISO(latest), 'd MMM') : '—',
      icon: Clock,
      foot: latest ? 'the newest note' : 'nothing written yet',
    },
  ]

  return (
    <main>
      <PageHeader
        title="Notes"
        subtitle={notes.data ? `${total} ${total === 1 ? 'note' : 'notes'}` : undefined}
        tagline={['Think', 'Write', 'Keep']}
      />
      {notes.data && <StatRow stats={stats} />}
      <div className="space-y-5 sm:space-y-6">
        <Tile title="Add note" icon={NotebookPen}>
          <NoteForm onSave={(body) => crud.create.mutateAsync(body)} />
        </Tile>
        {notes.isPending && <Empty>Loading…</Empty>}
        {notes.data?.length === 0 && (
          <div className="surface flex flex-col items-center gap-2 rounded-[1.75rem] py-12 text-center">
            <StickyNote className="size-10 text-slate-300" aria-hidden="true" />
            <p className="text-sm text-slate-600">No notes yet</p>
          </div>
        )}
        {/* Notes as cards in columns, like pinned paper */}
        <ul
          aria-label="Notes"
          className="gap-5 [column-fill:_balance] sm:columns-2 sm:gap-6 xl:columns-3"
        >
          {notes.data?.map((n) => (
            <li
              key={n.id}
              className="surface mb-5 flex break-inside-avoid flex-col gap-3 rounded-[1.5rem] p-5 sm:mb-6"
            >
              <p className="whitespace-pre-wrap break-words text-[15px] leading-relaxed text-slate-900">
                {n.text}
              </p>
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs text-slate-500">
                  {format(parseISO(n.created), 'd MMM yyyy, HH:mm')}
                </span>
                <ConfirmDelete what="note" onConfirm={() => crud.remove.mutate(n.id)} />
              </div>
            </li>
          ))}
        </ul>
      </div>
      <Motto icon={Feather}>Write it down, let it go.</Motto>
    </main>
  )
}
