import type { CommandCard as Card, ConfirmIn } from '../../api/client'
import EventForm from '../../forms/EventForm'
import ExpenseForm from '../../forms/ExpenseForm'
import MailDraftForm from '../../forms/MailDraftForm'
import MealCardForm from '../../forms/MealCardForm'
import NoteForm from '../../forms/NoteForm'
import ReminderForm from '../../forms/ReminderForm'
import { hhmm } from '../../format'

const YES: Partial<Record<Card['tool'], string>> = {
  web_search: 'Yes, search',
  ask_assistant: 'Yes, ask',
  delete_item: 'Yes, delete',
  grocery_edit: 'Yes, do it',
}

type Props = {
  card: Card
  today: string
  currency: string
  categories: string[]
  /** Sends the (possibly edited) fields; resolves when saved. */
  onConfirm: (body: Omit<ConfirmIn, 'command_id'>) => Promise<unknown>
  onCancel: () => void
}

/**
 * "The model proposes, the program decides": every write from chat shows up here first,
 * as the normal form filled in with Needle's guess. Nothing is saved until Save.
 */
export default function CommandCard({ card, today, currency, categories, ...rest }: Props) {
  const { onConfirm, onCancel } = rest
  const tool = card.tool
  return (
    <div className="rounded-lg border border-sky-200 bg-sky-50/50 p-3">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <p className="font-medium">{card.question}</p>
        {card.confidence != null && (
          <span className="text-xs text-slate-500">
            confidence {Math.round(card.confidence * 100)}%
          </span>
        )}
      </div>
      {card.warnings.length > 0 && (
        <ul className="mb-2 list-inside list-disc text-sm text-amber-800">
          {card.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
      {card.event && (
        <EventForm
          defaultDate={today}
          draft={{
            date: card.event.date ?? '',
            allDay: card.event.all_day,
            start: hhmm(card.event.start),
            end: hhmm(card.event.end),
            title: card.event.title,
            place: card.event.place,
          }}
          onSave={(event) => onConfirm({ tool, event })}
          onCancel={onCancel}
        />
      )}
      {card.reminder && (
        <ReminderForm
          defaultDate={today}
          draft={{
            kind: card.reminder.kind,
            date: card.reminder.date ?? '',
            weekday: String(card.reminder.weekday ?? 0),
            time: hhmm(card.reminder.time),
            text: card.reminder.text,
          }}
          onSave={(reminder) => onConfirm({ tool, reminder })}
          onCancel={onCancel}
        />
      )}
      {card.expense && (
        <ExpenseForm
          defaultDate={today}
          categories={categories}
          currency={currency}
          draft={{
            date: card.expense.date ?? today,
            amount: card.expense.amount != null ? String(Number(card.expense.amount)) : '',
            category: card.expense.category,
            note: card.expense.note,
          }}
          onSave={(expense) => onConfirm({ tool, expense })}
          onCancel={onCancel}
        />
      )}
      {card.note && (
        <NoteForm
          draft={{ text: card.note.text }}
          onSave={(note) => onConfirm({ tool, note })}
          onCancel={onCancel}
        />
      )}
      {card.mail_draft && (
        <MailDraftForm
          draft={card.mail_draft}
          onSave={(mail_draft) => onConfirm({ tool, mail_draft })}
          onCancel={onCancel}
        />
      )}
      {card.meal && (
        <MealCardForm
          draft={card.meal}
          onSave={(meal) => onConfirm({ tool, meal })}
          onCancel={onCancel}
        />
      )}
      {card.read_args && (
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => onConfirm({ tool, read_args: card.read_args })}
            className="rounded-lg bg-sky-700 px-4 py-2 text-sm font-medium text-white hover:bg-sky-800"
          >
            {YES[tool] ?? 'Yes, show me'}
          </button>
          <button
            type="button"
            onClick={onCancel}
            className="rounded-lg px-4 py-2 text-sm text-slate-600 hover:bg-slate-100"
          >
            No
          </button>
        </div>
      )}
    </div>
  )
}
