import {
  Cloud,
  CloudDrizzle,
  CloudFog,
  CloudLightning,
  CloudMoon,
  CloudRain,
  CloudSnow,
  CloudSun,
  Moon,
  Sun,
  type LucideProps,
} from 'lucide-react'

/** WMO weather code (Open-Meteo) to an icon. Night swaps the sun for the moon. */
export default function WeatherIcon({
  code,
  night,
  ...props
}: { code: number; night?: boolean } & LucideProps) {
  const Icon =
    code === 0
      ? night
        ? Moon
        : Sun
      : code <= 2
        ? night
          ? CloudMoon
          : CloudSun
        : code === 3
          ? Cloud
          : code <= 48
            ? CloudFog
            : code <= 57
              ? CloudDrizzle
              : code <= 67 || (code >= 80 && code <= 82)
                ? CloudRain
                : code <= 86
                  ? CloudSnow
                  : CloudLightning
  return <Icon aria-hidden="true" {...props} />
}
