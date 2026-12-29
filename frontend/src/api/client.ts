import type { components } from './schema'

type Schemas = components['schemas']

export type Status = Schemas['Status']
export type Dashboard = Schemas['Dashboard']
export type Today = Schemas['Today']
export type Weather = Schemas['Weather']
export type TodayReminder = Schemas['TodayReminder']
export type DayEvents = Schemas['DayEvents']
export type CalendarEvent = Schemas['Event']
export type Money = Schemas['Money']
export type PeriodTotal = Schemas['PeriodTotal']
export type ParseWarning = Schemas['ParseWarning']
export type Reminder = Schemas['Reminder']
export type Expense = Schemas['Expense']
export type Note = Schemas['Note']
export type Preferences = Schemas['Preferences']
export type EventIn = Schemas['EventIn']
export type ReminderIn = Schemas['ReminderIn']
export type ExpenseIn = Schemas['ExpenseIn']
export type NoteIn = Schemas['NoteIn']
export type CommandResponse = Schemas['CommandResponse']
export type CommandItem = CommandResponse['items'][number]
export type CommandCard = Schemas['Card']
export type CommandResult = Schemas['Result']
export type Guide = Schemas['Guide']
export type GuideTopic = Schemas['GuideTopic']
export type ConfirmIn = Schemas['ConfirmIn']
export type ToolName = ConfirmIn['tool']
export type Briefing = Schemas['Briefing']
export type NewsItem = Schemas['NewsItem']
export type News = Schemas['News']
export type Dinner = Schemas['Dinner']
export type SettingsOut = Schemas['SettingsOut']
export type KeyStatus = Schemas['KeyStatus']
export type SearchResult = Schemas['SearchResult']
export type KeyTest = Schemas['TestOut']
export type TelegramStatus = Schemas['TelegramStatus']
export type TelegramBot = Schemas['BotOut']
export type TelegramTest = Schemas['TelegramTestOut']
export type FrontierStatus = Schemas['FrontierStatus']
export type FrontierTest = Schemas['FrontierTest']
export type GoogleStatus = Schemas['GoogleStatus']
export type MailSummary = Schemas['Mail']
export type MailItem = Schemas['MailItem']
export type MailDraft = Schemas['MailDraft']
export type MailDraftIn = Schemas['MailDraftIn']
export type MailMessage = Schemas['MailMessage']
export type Routes = Schemas['Routes']
export type RouteOption = Schemas['RouteOption']
export type RouteSettings = Schemas['RouteSettings']
export type HealthOverview = Schemas['HealthOverview']
export type PersonHealth = Schemas['PersonHealth']
export type HealthReading = Schemas['Reading']
export type HealthGoal = Schemas['GoalOut']
export type HealthKind = HealthGoal['kind']
export type ReadingIn = Schemas['ReadingIn']
export type GoalIn = Schemas['GoalIn']
export type PlanProposal = Schemas['PlanProposal']
export type FoodDraft = Schemas['FoodDraft']
export type FoodItem = Schemas['FoodItem']
export type OffersView = Schemas['OffersView']
export type OfferResult = Schemas['OfferResult']
export type ItemOffers = Schemas['ItemOffers']
export type Profile = Schemas['Profile-Output']
export type ProfileIn = Schemas['Profile-Input']
export type ProfileOut = Schemas['ProfileOut']
export type UpcomingDate = Schemas['UpcomingDate']
export type Occasion = Schemas['Occasion']
export type BackupsOut = Schemas['BackupsOut']
export type BackupInfo = Schemas['BackupInfo']
export type Drive = Schemas['Drive']
export type RestoreOut = Schemas['RestoreOut']
export type BudgetStatus = Schemas['BudgetStatus']
export type DayTotal = Schemas['DayTotal']
export type Appearance = Required<Schemas['Appearance']> // defaults filled in by the Pi
export type TilePlace = Schemas['TilePlace']
export type TileId = TilePlace['id']
export type Wallpaper = Schemas['Wallpaper']
export type Circle = Schemas['Circle']
export type CircleOverview = Schemas['CircleOut']
export type CirclesOut = Schemas['CirclesOut']
export type Person = Required<Schemas['Person']>
export type PersonIn = Schemas['PersonIn']
export type CircleEvent = Schemas['CircleEvent']
export type CircleEventIn = Schemas['CircleEventIn']
export type EventCategory = CircleEvent['category']
export type Food = Schemas['Food']
export type FoodIn = Schemas['FoodIn']
export type FoodOut = Schemas['FoodOut']
export type FoodDay = Schemas['DayOut']
export type Meal = Food['meals'][number]
export type MealWish = Schemas['MealWish']
export type Transcript = Schemas['Transcript']

export class ApiError extends Error {}

type Detail = string | { loc?: (string | number)[]; msg: string }[] | undefined

/** FastAPI sends either a plain message or a list of field errors; make it one sentence. */
export function errorMessage(detail: Detail, status: number): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((e) => {
        const field = e.loc?.filter((p) => p !== 'body').join('.')
        const msg = e.msg.replace(/^Value error, /, '')
        return field && !msg.includes(String(field)) ? `${field}: ${msg}` : msg
      })
      .join('; ')
  }
  return `Request failed (${status})`
}

async function failure(resp: Response): Promise<ApiError> {
  let detail: Detail
  try {
    detail = (await resp.json()).detail
  } catch {
    detail = undefined
  }
  return new ApiError(errorMessage(detail, resp.status))
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const resp = await fetch(path, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!resp.ok) throw await failure(resp)
  return (resp.status === 204 ? undefined : await resp.json()) as T
}

export const getJson = <T>(path: string) => request<T>('GET', path)
export const postJson = <T>(path: string, body: unknown) => request<T>('POST', path, body)
export const putJson = <T>(path: string, body: unknown) => request<T>('PUT', path, body)
export const del = (path: string) => request<void>('DELETE', path)
/** A DELETE that answers with JSON (the grocery calls return the whole saved state). */
export const delJson = <T>(path: string) => request<T>('DELETE', path)

/** POST a recording (audio/wav) and read the JSON answer. */
export async function postAudio<T>(path: string, audio: Blob): Promise<T> {
  return postFile<T>(path, audio, 'audio/wav')
}

/** POST a file as the raw body (a recording, a backup zip) and read the JSON answer. */
export async function postFile<T>(path: string, file: Blob, type: string): Promise<T> {
  const resp = await fetch(path, { method: 'POST', headers: { 'Content-Type': type }, body: file })
  if (!resp.ok) throw await failure(resp)
  return (await resp.json()) as T
}

/** POST and read a plain-text stream, handing each piece over as it arrives. */
export async function streamText(
  path: string,
  body: unknown,
  onPiece: (piece: string) => void,
  onHeaders?: (headers: Headers) => void,
): Promise<void> {
  const resp = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!resp.ok) throw await failure(resp)
  onHeaders?.(resp.headers)
  if (!resp.body) {
    onPiece(await resp.text())
    return
  }
  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    const piece = decoder.decode(value, { stream: true })
    if (piece) onPiece(piece)
  }
  const rest = decoder.decode()
  if (rest) onPiece(rest)
}

export type ReceiptDraft = Schemas['Draft']
export type ReceiptDraftItem = Schemas['DraftItem']
export type ReceiptCommit = Schemas['CommitIn']
export type ReceiptItemIn = Schemas['ItemIn']
export type ReceiptCommitted = Schemas['Committed']
export type ReceiptsStatus = Schemas['ReceiptsStatus']
export type Receipt = Schemas['Receipt']
export type ReceiptItem = Schemas['ReceiptItem']

export type GroceryState = Schemas['GroceryState']
export type GroceryLine = Schemas['GroceryLine']
export type GrocerySuggestion = Schemas['GrocerySuggestion']
export type GroceryRule = Schemas['GroceryRule']
