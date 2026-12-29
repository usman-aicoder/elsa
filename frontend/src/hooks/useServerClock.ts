import { useEffect, useMemo, useState } from 'react'

/**
 * The Pi is the authority on time: keep ticking from the server's "now" and show it in
 * the Pi's timezone, whatever the browser's clock or timezone says.
 */
export function useServerClock(serverNow: string, timeZone: string, hour12 = false): string {
  const offsetMs = useMemo(() => Date.parse(serverNow) - Date.now(), [serverNow])
  const [tick, setTick] = useState(() => Date.now())

  useEffect(() => {
    const id = setInterval(() => setTick(Date.now()), 1000)
    return () => clearInterval(id)
  }, [])

  return new Intl.DateTimeFormat('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    hour12,
    timeZone,
  }).format(new Date(tick + offsetMs))
}
