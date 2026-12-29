import type { Profile, ProfileIn } from '../api/client'
import { isValidDate, type Errors } from '../forms/validate'

/** The onboarding form as the user types it: everything is text until saved. */
export type FamilyRow = { name: string; relation: string; birthday: string }
export type DateRow = { label: string; month: string; day: string; year: string }
export type Draft = { family: FamilyRow[]; budget: string; dates: DateRow[]; notes: string }

export const emptyFamily = (): FamilyRow => ({ name: '', relation: '', birthday: '' })
export const emptyDate = (): DateRow => ({ label: '', month: '', day: '', year: '' })

export function fromProfile(p: Profile | undefined): Draft {
  return {
    family: p?.family.length
      ? p.family.map((f) => ({
          name: f.name,
          relation: f.relation ?? '',
          birthday: f.birthday ?? '',
        }))
      : [emptyFamily()],
    budget: p?.monthly_budget ? String(Number(p.monthly_budget)) : '',
    dates: p?.important_dates.length
      ? p.important_dates.map((d) => ({
          label: d.label,
          month: String(d.month),
          day: String(d.day),
          year: d.year ? String(d.year) : '',
        }))
      : [emptyDate()],
    notes: (p?.notes ?? []).join('\n'),
  }
}

const blank = (o: Record<string, string>) => Object.values(o).every((v) => !v.trim())
const pipe = (v: string) => v.includes('|')

export function checkFamily(rows: FamilyRow[]): Errors {
  const e: Errors = {}
  rows.forEach((r, i) => {
    if (blank(r)) return
    if (!r.name.trim()) e[`family.${i}.name`] = 'Add a name, or remove this row'
    else if (r.name.trim().length > 60) e[`family.${i}.name`] = 'At most 60 characters'
    if (pipe(r.name) || pipe(r.relation)) e[`family.${i}.name`] = 'Must not contain "|"'
    if (r.relation.trim().length > 40) e[`family.${i}.relation`] = 'At most 40 characters'
    if (r.birthday && !isValidDate(r.birthday)) e[`family.${i}.birthday`] = 'Not a real date'
  })
  return e
}

export function checkBudget(budget: string): Errors {
  const v = budget.trim()
  if (!v) return {}
  const n = Number(v)
  if (!Number.isFinite(n) || n <= 0) return { budget: 'Enter an amount above 0, or skip' }
  if (n > 10_000_000) return { budget: 'That is more than 10 million' }
  if (!/^\d+(\.\d{1,2})?$/.test(v)) return { budget: 'Use at most 2 decimals' }
  return {}
}

export function checkDates(rows: DateRow[]): Errors {
  const e: Errors = {}
  rows.forEach((r, i) => {
    if (blank(r)) return
    if (!r.label.trim()) e[`dates.${i}.label`] = 'What is the date for?'
    else if (pipe(r.label)) e[`dates.${i}.label`] = 'Must not contain "|"'
    else if (r.label.trim().length > 80) e[`dates.${i}.label`] = 'At most 80 characters'
    const year = r.year.trim()
    if (year && !/^(19|20)\d\d$|^2100$/.test(year)) e[`dates.${i}.year`] = 'A year like 2015'
    const probe = `${year || '2000'}-${r.month.padStart(2, '0')}-${r.day.padStart(2, '0')}`
    if (!r.month || !r.day || !isValidDate(probe)) e[`dates.${i}.day`] = 'Pick a real day'
  })
  return e
}

export function checkNotes(notes: string): Errors {
  const lines = noteLines(notes)
  if (lines.length > 30) return { notes: 'At most 30 notes' }
  if (lines.some((l) => l.length > 300)) return { notes: 'A note can be at most 300 characters' }
  return {}
}

const noteLines = (notes: string) =>
  notes
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)

export function toProfile(d: Draft): ProfileIn {
  return {
    family: d.family
      .filter((r) => !blank(r))
      .map((r) => ({
        name: r.name.trim(),
        relation: r.relation.trim(),
        birthday: r.birthday || null,
      })),
    monthly_budget: d.budget.trim() || null,
    important_dates: d.dates
      .filter((r) => !blank(r))
      .map((r) => ({
        label: r.label.trim(),
        month: Number(r.month),
        day: Number(r.day),
        year: r.year.trim() ? Number(r.year) : null,
      })),
    notes: noteLines(d.notes),
  }
}
