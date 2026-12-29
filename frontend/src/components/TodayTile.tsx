import { format, parseISO } from 'date-fns'
import type { Today, Weather } from '../api/client'
import { greeting, usePeriod } from '../ambience/period'
import { longDate } from '../format'
import { useServerClock } from '../hooks/useServerClock'
import WeatherIcon from './WeatherIcon'

type Props = { today: Today; weather: Weather | null; name?: string; clock24h?: boolean }

/** The top of the home screen: written straight on the wallpaper, no card. */
export default function TodayTile({ today, weather, name = '', clock24h = true }: Props) {
  const clock = useServerClock(today.now, today.timezone, !clock24h)
  const night = usePeriod() === 'night'
  const forecast = weather?.daily.find((d) => d.date === today.date)

  return (
    <section
      aria-label="Today"
      className="flex flex-wrap items-end justify-between gap-x-10 gap-y-5 pb-2 pt-2 sm:pt-6"
    >
      <div>
        <p className="on-backdrop font-display text-xl font-medium sm:text-2xl">
          {greeting(new Date())}
          {name && `, ${name}`}
        </p>
        <p className="on-backdrop figure text-7xl leading-none font-semibold sm:text-8xl">
          {clock}
        </p>
        <p className="on-backdrop mt-2 text-lg font-medium sm:text-xl">{longDate(today.date)}</p>
      </div>

      {weather ? (
        <div className="on-backdrop flex items-center gap-4">
          <WeatherIcon
            code={weather.current.weather_code}
            night={night}
            className="size-12 stroke-[1.5] sm:size-14"
          />
          <div className="text-sm">
            <p className="text-base">
              <span className="figure text-3xl font-semibold">
                {Math.round(weather.current.temperature_c)}°
              </span>{' '}
              {weather.current.description} in {weather.location}
            </p>
            {forecast && (
              <p className="on-backdrop-muted">
                High {Math.round(forecast.max_c)}° · Low {Math.round(forecast.min_c)}°
                {forecast.precipitation_probability != null &&
                  ` · Rain ${forecast.precipitation_probability}%`}
              </p>
            )}
            {weather.stale && (
              <p className="on-backdrop-muted">
                Last updated {format(parseISO(weather.fetched_at), 'HH:mm, d MMM')}
              </p>
            )}
          </div>
        </div>
      ) : (
        <p className="on-backdrop-muted text-sm">Weather not available yet</p>
      )}
    </section>
  )
}
