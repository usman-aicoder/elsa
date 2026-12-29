import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import RemindersTile from '../components/RemindersTile'
import { dashboard } from '../test/fixtures'
import EventForm from './EventForm'
import ExpenseForm from './ExpenseForm'
import { ConfirmDelete } from './FormParts'
import ReminderForm from './ReminderForm'

const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
const save = () => fireEvent.click(screen.getByRole('button', { name: 'Save' }))

describe('EventForm', () => {
  it('shows errors and saves nothing when the title is empty', async () => {
    const onSave = vi.fn()
    render(<EventForm defaultDate="2026-10-30" onSave={onSave} />)
    save()
    expect(await screen.findByText('Title is required')).toBeInTheDocument()
    expect(onSave).not.toHaveBeenCalled()
  })

  it('sends exactly what was typed', async () => {
    const onSave = vi.fn().mockResolvedValue({})
    render(<EventForm defaultDate="2026-10-30" onSave={onSave} />)
    type('Title', ' Gym ')
    type('Start', '08:15')
    type('End (optional)', '09:00')
    save()
    await waitFor(() =>
      expect(onSave).toHaveBeenCalledWith({
        date: '2026-10-30',
        all_day: false,
        start: '08:15',
        end: '09:00',
        title: 'Gym',
        place: '',
      }),
    )
  })

  it('saves the edited fields of an existing event', async () => {
    const onSave = vi.fn().mockResolvedValue({})
    const dentist = dashboard.week[4].events[0]
    render(<EventForm initial={dentist} defaultDate="2026-10-30" onSave={onSave} />)
    expect(screen.getByLabelText('Title')).toHaveValue('Dentist')
    type('Title', 'Dentist (moved)')
    type('Date', '2026-11-04')
    save()
    await waitFor(() =>
      expect(onSave).toHaveBeenCalledWith({
        date: '2026-11-04',
        all_day: false,
        start: '09:00',
        end: '10:00',
        title: 'Dentist (moved)',
        place: 'Odenplan',
      }),
    )
  })

  it("shows the server's message when the backend refuses", async () => {
    const onSave = vi.fn().mockRejectedValue(new Error('end time must be after start time'))
    render(<EventForm defaultDate="2026-10-30" onSave={onSave} />)
    type('Title', 'Gym')
    type('Start', '08:00')
    save()
    expect(await screen.findByRole('alert')).toHaveTextContent('end time must be after start')
  })
})

describe('ExpenseForm', () => {
  const props = { defaultDate: '2026-10-30', categories: ['groceries'], currency: 'SEK' }

  it('rejects a negative amount', async () => {
    const onSave = vi.fn()
    render(<ExpenseForm {...props} onSave={onSave} />)
    type('Amount (SEK)', '-20')
    type('Category', 'groceries')
    save()
    expect(await screen.findByText('Amount must be more than 0')).toBeInTheDocument()
    expect(onSave).not.toHaveBeenCalled()
  })

  it('rejects a bad date', async () => {
    const onSave = vi.fn()
    render(<ExpenseForm {...props} onSave={onSave} />)
    type('Amount (SEK)', '20')
    type('Category', 'groceries')
    type('Date', '2026-02-30')
    save()
    expect(await screen.findByText('Enter a valid date')).toBeInTheDocument()
    expect(onSave).not.toHaveBeenCalled()
  })

  it('accepts a decimal comma and sends a dot', async () => {
    const onSave = vi.fn().mockResolvedValue({})
    render(<ExpenseForm {...props} onSave={onSave} />)
    type('Amount (SEK)', '49,50')
    type('Category', 'groceries')
    type('Note (optional)', 'ICA')
    save()
    await waitFor(() =>
      expect(onSave).toHaveBeenCalledWith({
        date: '2026-10-30',
        amount: '49.50',
        category: 'groceries',
        note: 'ICA',
      }),
    )
  })
})

describe('ReminderForm', () => {
  it('asks for a weekday and time for weekly reminders', async () => {
    const onSave = vi.fn().mockResolvedValue({})
    render(<ReminderForm defaultDate="2026-10-30" onSave={onSave} />)
    type('Reminder', 'Choir')
    type('Repeats', 'weekly')
    type('Day', '2')
    save()
    expect(await screen.findByText('Enter a valid time')).toBeInTheDocument()
    type('Time', '19:00')
    save()
    await waitFor(() =>
      expect(onSave).toHaveBeenCalledWith({
        kind: 'weekly',
        date: null,
        weekday: 2,
        time: '19:00',
        text: 'Choir',
      }),
    )
  })
})

describe('ConfirmDelete', () => {
  it('needs a second click', () => {
    const onConfirm = vi.fn()
    render(<ConfirmDelete what="Dentist" onConfirm={onConfirm} />)
    fireEvent.click(screen.getByRole('button', { name: 'Delete Dentist' }))
    expect(onConfirm).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'No' }))
    fireEvent.click(screen.getByRole('button', { name: 'Delete Dentist' }))
    fireEvent.click(screen.getByRole('button', { name: 'Yes, delete' }))
    expect(onConfirm).toHaveBeenCalledOnce()
  })
})

describe('RemindersTile ticking', () => {
  it('reports the reminder and its new state', () => {
    const onToggle = vi.fn()
    render(
      <RemindersTile
        reminders={dashboard.reminders}
        today={dashboard.today.date}
        onToggle={onToggle}
      />,
    )
    fireEvent.click(screen.getByRole('checkbox', { name: /Put out the recycling/ }))
    expect(onToggle).toHaveBeenCalledWith('r-56ef', true)
    fireEvent.click(screen.getByRole('checkbox', { name: /Water the plants/ }))
    expect(onToggle).toHaveBeenCalledWith('r-12ab', false)
  })
})

describe('Field errors', () => {
  it('keep the label clean and are linked to the input', async () => {
    render(<EventForm defaultDate="2026-10-30" onSave={vi.fn()} />)
    save()
    const title = await screen.findByLabelText('Title')
    expect(title).toHaveAccessibleDescription('Title is required')
    expect(title).toHaveAttribute('aria-invalid', 'true')
  })
})
