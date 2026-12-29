import type { ReactNode } from 'react'

type Props = { title: string; subtitle?: ReactNode; tagline?: string[]; actions?: ReactNode }

/** The top of an inside page, written on the wallpaper like the home screen's greeting: the
 * title in the display face, then an optional tagline ("Eat · Move · Rest") between rules. */
export default function PageHeader({ title, subtitle, tagline, actions }: Props) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3 pt-1 sm:mb-7 sm:pt-3">
      <div className="min-w-0">
        <h1 className="on-backdrop font-display text-4xl font-semibold tracking-tight sm:text-5xl">
          {title}
        </h1>
        {tagline && tagline.length > 0 && (
          <p className="on-backdrop-muted mt-2 flex items-center gap-3 text-sm font-medium tracking-wide">
            <span aria-hidden="true" className="h-px w-6 bg-current opacity-50" />
            {tagline.join(' · ')}
            <span aria-hidden="true" className="h-px w-16 bg-current opacity-50" />
          </p>
        )}
        {subtitle && (
          <p className="on-backdrop-muted mt-1.5 text-sm leading-relaxed sm:text-base">
            {subtitle}
          </p>
        )}
      </div>
      {actions}
    </div>
  )
}
