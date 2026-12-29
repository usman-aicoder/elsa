import { useEffect, useState } from 'react'
import { useAppearance } from '../appearance'
import { useTheme } from '../theme'
import { usePeriod, type Period } from './period'
import { SceneArt } from './SceneArt'
import { SKIES, sceneOfTheDay } from './scenes'

/** A photo is tinted for the time of day, so it changes with the scenes. */
const PHOTO_TINT: Record<Period, string> = {
  morning: 'linear-gradient(180deg, rgb(255 214 170 / 0.22), rgb(255 236 220 / 0.05))',
  noon: 'linear-gradient(180deg, rgb(255 255 255 / 0.12), rgb(255 255 255 / 0))',
  afternoon: 'linear-gradient(180deg, rgb(140 120 190 / 0.25), rgb(255 150 90 / 0.2))',
  night: 'linear-gradient(180deg, rgb(4 8 30 / 0.7), rgb(10 18 50 / 0.5))',
}

type Look = { source: string; period: Period; dim: boolean }
const keyOf = (l: Look) => `${l.source}|${l.period}|${l.dim}`

function Layer({ look, fade }: { look: Look; fade: boolean }) {
  const photo = look.source.startsWith('photo:') ? look.source.slice(6) : null
  return (
    <div
      className="absolute inset-0"
      style={fade ? { animation: 'fade-in 1.6s ease-out both' } : undefined}
    >
      {photo ? (
        <>
          <img
            src={`/api/wallpapers/${photo}`}
            alt=""
            className="absolute inset-0 h-full w-full object-cover"
          />
          <div className="absolute inset-0" style={{ background: PHOTO_TINT[look.period] }} />
        </>
      ) : (
        <SceneArt
          scene={look.source.slice(6)}
          period={look.period}
          className="absolute inset-0 h-full w-full"
        />
      )}
      {/* Dark mode by day: the daytime scene, dimmed, so light text and dark cards sit well */}
      {look.dim && <div className="absolute inset-0 bg-[#020617]/55" />}
    </div>
  )
}

/** The wallpaper behind every page. Cross-fades when the time of day or the choice changes. */
export default function Backdrop() {
  const a = useAppearance()
  const period = usePeriod()
  const { dark } = useTheme()
  const source = a.wallpaper.startsWith('photo:')
    ? a.wallpaper
    : `scene:${a.wallpaper_daily ? sceneOfTheDay(new Date()) : a.wallpaper.slice(6)}`
  const look: Look = { source, period, dim: dark && period !== 'night' }
  const key = keyOf(look)
  const [shown, setShown] = useState<Look[]>([look])

  useEffect(() => {
    setShown((s) => (keyOf(s[s.length - 1]) === key ? s : [s[s.length - 1], look]))
    const t = setTimeout(() => setShown((s) => s.slice(-1)), 1700)
    return () => clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` captures `look`
  }, [key])

  // Text on the wallpaper (greeting, clock) follows how dark the picture is.
  const backdropDark = period === 'night' || look.dim
  useEffect(() => {
    document.documentElement.dataset.backdrop = backdropDark ? 'dark' : 'light'
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute('content', look.dim ? '#020617' : SKIES[period].top)
  }, [backdropDark, look.dim, period])

  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      {shown.map((l, i) => (
        <Layer key={keyOf(l)} look={l} fade={i > 0} />
      ))}
    </div>
  )
}
