import PageHeader from '../components/PageHeader'
import { ChevronDown, ChevronUp, ImagePlus, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { PERIODS, setPreview, usePeriod, usePreview } from '../ambience/period'
import { SceneArt } from '../ambience/SceneArt'
import { SCENES } from '../ambience/scenes'
import type { Appearance, TilePlace } from '../api/client'
import {
  useAppearance,
  useRemoveWallpaper,
  useSaveAppearance,
  useUploadWallpaper,
  useWallpapers,
} from '../appearance'
import BackupSettings from '../components/BackupSettings'
import FoodSettings from '../components/FoodSettings'
import FrontierSettings from '../components/FrontierSettings'
import TrainingSettings from '../components/TrainingSettings'
import GoogleSettings from '../components/GoogleSettings'
import RouteSettings from '../components/RouteSettings'
import TelegramSettings from '../components/TelegramSettings'
import { TILES } from '../components/homeTiles'
import { Section, Segmented, Switch } from '../components/ui/controls'
import { inputClass, primaryButton } from '../forms/FormParts'
import { setDisplayDevice, useDisplayDevice } from '../displayDevice'
import { useRemoveKey, useSaveKey, useSettings, useTestKey } from '../hooks/useSettings'
import { setChoice, useTheme, type ThemeChoice } from '../theme'

const ACCENTS: { value: Appearance['accent']; label: string; colour: string }[] = [
  { value: 'ocean', label: 'Ocean', colour: '#0284c7' },
  { value: 'teal', label: 'Teal', colour: '#0d9488' },
  { value: 'indigo', label: 'Indigo', colour: '#4f46e5' },
  { value: 'plum', label: 'Plum', colour: '#9333ea' },
  { value: 'graphite', label: 'Graphite', colour: '#52525b' },
]

const PLACES: { value: TilePlace['place']; label: string }[] = [
  { value: 'home', label: 'Home' },
  { value: 'more', label: 'Popup' },
  { value: 'hidden', label: 'Off' },
]

const pick =
  'relative overflow-hidden rounded-2xl ring-offset-2 transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500'

function Look({ a, save }: { a: Appearance; save: (c: Partial<Appearance>) => void }) {
  const { choice } = useTheme()
  return (
    <Section
      title="Look"
      description="Light and dark are chosen per device; the rest applies to every screen in the home."
    >
      <Segmented<ThemeChoice>
        label="Theme on this device"
        value={choice}
        onChange={setChoice}
        options={[
          { value: 'system', label: 'Auto' },
          { value: 'light', label: 'Light' },
          { value: 'dark', label: 'Dark' },
        ]}
      />
      <p className="-mt-1 text-xs text-slate-600">Auto is dark from 22:00 to 06:00.</p>
      <div className="flex flex-wrap items-center justify-between gap-3 py-1">
        <p className="text-sm font-medium text-slate-800">Accent colour</p>
        <div role="radiogroup" aria-label="Accent colour" className="flex gap-2">
          {ACCENTS.map((c) => (
            <button
              key={c.value}
              type="button"
              role="radio"
              aria-checked={a.accent === c.value}
              aria-label={c.label}
              title={c.label}
              onClick={() => save({ accent: c.value })}
              className={`size-8 rounded-full ring-offset-2 ring-offset-white transition ${
                a.accent === c.value ? 'ring-2 ring-slate-900' : 'hover:scale-110'
              }`}
              style={{ background: c.colour }}
            />
          ))}
        </div>
      </div>
      <Segmented<Appearance['cards']>
        label="Cards"
        value={a.cards}
        onChange={(cards) => save({ cards })}
        options={[
          { value: 'glass', label: 'Glass' },
          { value: 'solid', label: 'Solid' },
        ]}
      />
      <p className="-mt-1 text-xs text-slate-600">
        Solid is easier to read on busy photos, and lighter work for older tablets.
      </p>
    </Section>
  )
}

function Wallpapers({ a, save }: { a: Appearance; save: (c: Partial<Appearance>) => void }) {
  const period = usePeriod()
  const preview = usePreview()
  const photos = useWallpapers()
  const upload = useUploadWallpaper()
  const remove = useRemoveWallpaper()
  const file = useRef<HTMLInputElement>(null)
  useEffect(() => () => setPreview(null), []) // leaving Settings ends the preview

  return (
    <Section
      title="Wallpaper"
      description="The built-in scenes change with the time of day: morning 06–10, midday 10–16, afternoon 16–22 and night. Your own photos are tinted to match."
    >
      <div
        role="radiogroup"
        aria-label="Wallpaper"
        className="grid grid-cols-2 gap-3 sm:grid-cols-3"
      >
        {SCENES.map((s) => {
          const on = !a.wallpaper_daily && a.wallpaper === `scene:${s.id}`
          return (
            <button
              key={s.id}
              type="button"
              role="radio"
              aria-checked={on}
              onClick={() => save({ wallpaper: `scene:${s.id}`, wallpaper_daily: false })}
              className={`${pick} ${on ? 'ring-2 ring-sky-600' : ''}`}
            >
              <SceneArt
                scene={s.id}
                period={period}
                idPrefix={`thumb-${s.id}`}
                className="block aspect-[16/10] w-full"
              />
              <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/55 to-transparent px-3 pb-2 pt-6 text-left text-xs font-medium text-[#fff]">
                {s.label}
              </span>
            </button>
          )
        })}
        {(photos.data ?? []).map((p) => {
          const on = a.wallpaper === `photo:${p.name}`
          return (
            <div key={p.name} className="relative">
              <button
                type="button"
                role="radio"
                aria-checked={on}
                aria-label="Your photo"
                onClick={() => save({ wallpaper: `photo:${p.name}`, wallpaper_daily: false })}
                className={`${pick} block w-full ${on ? 'ring-2 ring-sky-600' : ''}`}
              >
                <img src={p.url} alt="" className="aspect-[16/10] w-full object-cover" />
              </button>
              <button
                type="button"
                onClick={() => remove.mutate(p.name)}
                aria-label="Remove this photo"
                className="absolute right-2 top-2 grid size-8 place-items-center rounded-full bg-black/50 text-[#fff] hover:bg-black/70"
              >
                <Trash2 className="size-4" aria-hidden="true" />
              </button>
            </div>
          )
        })}
        <button
          type="button"
          onClick={() => file.current?.click()}
          disabled={upload.isPending}
          className="flex aspect-[16/10] flex-col items-center justify-center gap-1.5 rounded-2xl border-2 border-dashed border-slate-900/15 text-sm font-medium text-slate-600 hover:border-sky-500/50 hover:text-sky-700 disabled:opacity-50"
        >
          <ImagePlus className="size-6" aria-hidden="true" />
          {upload.isPending ? 'Uploading…' : 'Add a photo'}
        </button>
        <input
          ref={file}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          aria-label="Photo file"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0]
            e.target.value = ''
            if (f)
              upload.mutate(f, {
                onSuccess: (w) => save({ wallpaper: `photo:${w.name}`, wallpaper_daily: false }),
              })
          }}
        />
      </div>
      {upload.isError && (
        <p role="alert" className="text-sm text-rose-700">
          {upload.error.message}
        </p>
      )}
      <p className="text-xs text-slate-600">
        Photos up to 10 MB (JPEG, PNG or WebP), stored on the Pi.
      </p>
      <Switch
        label="A different scene every day"
        checked={a.wallpaper_daily}
        onChange={(on) =>
          save({ wallpaper_daily: on, wallpaper: on ? 'scene:hills' : a.wallpaper })
        }
      />
      <Segmented<string>
        label="Preview the time of day"
        value={preview ?? 'now'}
        onChange={(v) => setPreview(v === 'now' ? null : (v as typeof period))}
        options={[
          { value: 'now', label: 'Now' },
          ...PERIODS.map((p) => ({ value: p.id, label: p.label })),
        ]}
      />
    </Section>
  )
}

function HomeScreen({ a, save }: { a: Appearance; save: (c: Partial<Appearance>) => void }) {
  const [name, setName] = useState(a.name)
  useEffect(() => setName(a.name), [a.name])
  const commitName = () => name.trim() !== a.name && save({ name: name.trim() })

  function move(i: number, by: number) {
    const tiles = [...a.tiles]
    const j = i + by
    if (j < 0 || j >= tiles.length) return
    ;[tiles[i], tiles[j]] = [tiles[j], tiles[i]]
    save({ tiles })
  }

  return (
    <Section title="Home screen">
      <label className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-1">
        <span className="text-sm font-medium text-slate-800">Your name, for the greeting</span>
        <input
          value={name}
          maxLength={40}
          onChange={(e) => setName(e.target.value)}
          onBlur={commitName}
          onKeyDown={(e) => e.key === 'Enter' && commitName()}
          placeholder="e.g. Alex"
          className={`${inputClass} sm:w-60`}
        />
      </label>
      <Segmented<string>
        label="Clock"
        value={a.clock_24h ? '24' : '12'}
        onChange={(v) => save({ clock_24h: v === '24' })}
        options={[
          { value: '24', label: '14:30' },
          { value: '12', label: '2:30 pm' },
        ]}
      />
      <Segmented<number>
        label="Banner for important dates"
        value={a.dates_banner_days}
        onChange={(dates_banner_days) => save({ dates_banner_days })}
        options={[
          { value: 0, label: 'Off' },
          { value: 1, label: 'On the day' },
          { value: 7, label: 'A week ahead' },
          { value: 14, label: 'Two weeks' },
        ]}
      />
      <Switch
        label="News ticker along the top"
        checked={a.ticker}
        onChange={(ticker) => save({ ticker })}
      />
      {a.ticker && (
        <Segmented<Appearance['ticker_speed']>
          label="Ticker speed"
          value={a.ticker_speed}
          onChange={(ticker_speed) => save({ ticker_speed })}
          options={[
            { value: 'slow', label: 'Slow' },
            { value: 'normal', label: 'Normal' },
            { value: 'fast', label: 'Fast' },
          ]}
        />
      )}
      <div className="pt-2">
        <p className="text-sm font-medium text-slate-800">Tiles</p>
        <p className="text-xs text-slate-600">
          Home: on the main screen. Popup: a round button that opens it. Off: not shown.
        </p>
        <ol className="mt-3 divide-y divide-slate-900/5">
          {a.tiles.map((t, i) => {
            const { label, icon: Icon } = TILES[t.id]
            return (
              <li key={t.id} className="flex flex-wrap items-center gap-x-3 gap-y-2 py-2">
                <Icon className="size-4 text-sky-700" aria-hidden="true" />
                <span className="min-w-28 flex-1 text-sm">{label}</span>
                <Segmented<TilePlace['place']>
                  label={`Where ${label} goes`}
                  hideLabel
                  value={t.place}
                  onChange={(place) =>
                    save({ tiles: a.tiles.map((x) => (x.id === t.id ? { ...x, place } : x)) })
                  }
                  options={PLACES}
                />
                <span className="flex">
                  <button
                    type="button"
                    onClick={() => move(i, -1)}
                    disabled={i === 0}
                    aria-label={`Move ${label} up`}
                    className="grid size-8 place-items-center rounded-full text-slate-600 hover:bg-slate-900/5 disabled:opacity-30"
                  >
                    <ChevronUp className="size-4" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    onClick={() => move(i, 1)}
                    disabled={i === a.tiles.length - 1}
                    aria-label={`Move ${label} down`}
                    className="grid size-8 place-items-center rounded-full text-slate-600 hover:bg-slate-900/5 disabled:opacity-30"
                  >
                    <ChevronDown className="size-4" aria-hidden="true" />
                  </button>
                </span>
              </li>
            )
          })}
        </ol>
      </div>
    </Section>
  )
}

function Display({ a, save }: { a: Appearance; save: (c: Partial<Appearance>) => void }) {
  const device = useDisplayDevice()
  return (
    <Section
      title="Tablet display"
      description="A full-screen clock, today's plans and the headlines over the wallpaper, for a tablet on a stand. A tap opens the full app."
    >
      <Switch
        label="Use this device as a home display"
        hint="After a few minutes without a touch it goes back to the display."
        checked={device}
        onChange={setDisplayDevice}
      />
      <Segmented<number>
        label="Back to the display after"
        value={a.display_idle_minutes}
        onChange={(display_idle_minutes) => save({ display_idle_minutes })}
        options={[1, 3, 5, 10].map((m) => ({ value: m, label: `${m} min` }))}
      />
      <p className="text-xs text-slate-600">
        To keep the screen on, set the tablet's screen timeout to "never" while charging (or use a
        kiosk browser). Browsers only allow pages to keep the screen awake over https.
      </p>
      <Link
        to="/display"
        className="inline-flex rounded-full bg-sky-700 px-4 py-2 text-sm font-medium text-white hover:bg-sky-800"
      >
        Open the display
      </Link>
    </Section>
  )
}

function Perplexity() {
  const settings = useSettings()
  const saveKey = useSaveKey()
  const remove = useRemoveKey()
  const test = useTestKey()
  const [key, setKey] = useState('')
  const status = settings.data?.perplexity

  function submit(ev: FormEvent) {
    ev.preventDefault()
    if (!key.trim()) return
    saveKey.mutate(key.trim(), {
      onSuccess: () => {
        setKey('')
        test.reset()
      },
    })
  }

  const error = saveKey.error ?? remove.error ?? settings.error
  return (
    <Section
      title="Web search (Perplexity)"
      description={
        <>
          Used only when you confirm a web search. The key is stored on the Pi in{' '}
          <code>secrets.json</code> and is never shown again, only its last 4 characters.
        </>
      }
    >
      <p className="text-sm">
        {status?.set ? (
          <>
            Key set: <span className="font-mono">••••{status.last4}</span>
          </>
        ) : (
          'No key set.'
        )}
      </p>
      <form onSubmit={submit} className="flex flex-wrap gap-2">
        <input
          type="password"
          aria-label={status?.set ? 'New Perplexity key' : 'Perplexity key'}
          autoComplete="off"
          value={key}
          onChange={(e) => setKey(e.target.value)}
          placeholder="pplx-…"
          className={`${inputClass} min-w-0 flex-1 font-mono`}
        />
        <button type="submit" disabled={!key.trim() || saveKey.isPending} className={primaryButton}>
          {status?.set ? 'Replace' : 'Save'}
        </button>
      </form>
      {status?.set && (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => test.mutate()}
            disabled={test.isPending}
            className="rounded-full border border-slate-900/10 px-4 py-1.5 text-sm hover:bg-slate-900/5 disabled:opacity-50"
          >
            {test.isPending ? 'Testing…' : 'Test key'}
          </button>
          <button
            type="button"
            onClick={() => remove.mutate(undefined, { onSuccess: () => test.reset() })}
            disabled={remove.isPending}
            className="rounded-full px-4 py-1.5 text-sm text-rose-700 hover:bg-rose-50 disabled:opacity-50"
          >
            Remove key
          </button>
        </div>
      )}
      {test.data && (
        <p
          role="status"
          className={`text-sm ${test.data.ok ? 'text-emerald-800' : 'text-rose-700'}`}
        >
          {test.data.ok ? '✓ ' : ''}
          {test.data.message}
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-rose-700">
          {error.message}
        </p>
      )}
    </Section>
  )
}

export default function SettingsPage() {
  const a = useAppearance()
  const saveLook = useSaveAppearance()
  const save = (change: Partial<Appearance>) => saveLook.mutate({ ...a, ...change })

  return (
    <main className="mx-auto max-w-3xl space-y-5">
      <PageHeader title="Settings" tagline={['Make it yours']} />
      {saveLook.isError && (
        <p role="alert" className="surface rounded-2xl p-4 text-sm text-rose-700">
          Could not save: {saveLook.error.message}
        </p>
      )}
      <Look a={a} save={save} />
      <Wallpapers a={a} save={save} />
      <HomeScreen a={a} save={save} />
      <Display a={a} save={save} />
      <Section
        title="Family, budget and dates"
        description="What you told Elsa when you started: used for birthday reminders, the budget on the Expenses tab, and answers to your questions. Family, friends and their birthdays now live in Circles."
      >
        <div className="flex flex-wrap gap-2">
          <Link
            to="/circles"
            className="inline-flex rounded-full border border-slate-900/10 px-4 py-2 text-sm font-medium hover:bg-slate-900/5"
          >
            Open Circles
          </Link>
          <Link
            to="/welcome"
            className="inline-flex rounded-full border border-slate-900/10 px-4 py-2 text-sm font-medium hover:bg-slate-900/5"
          >
            Change your answers
          </Link>
        </div>
      </Section>
      <FoodSettings />
      <FrontierSettings />
      <TrainingSettings />
      <Perplexity />
      <TelegramSettings />
      <GoogleSettings />
      <RouteSettings />
      <BackupSettings />
    </main>
  )
}
