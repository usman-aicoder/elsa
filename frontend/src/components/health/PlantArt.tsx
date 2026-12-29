/** A small potted plant for the report card's banner: drawn here, in the health colours, so it
 * follows light and dark mode. Decoration only. */
export default function PlantArt({ className = '' }: { className?: string }) {
  const leaf = 'color-mix(in oklab, var(--hc-move) 78%, white)'
  const leafDark = 'color-mix(in oklab, var(--hc-move) 85%, black)'
  return (
    <svg viewBox="0 0 160 160" className={className} aria-hidden="true">
      <ellipse cx="80" cy="146" rx="46" ry="6" fill="var(--color-slate-500)" opacity="0.12" />
      <g strokeLinecap="round">
        <path d="M80 104 C80 80 78 62 74 40" stroke={leafDark} strokeWidth="3" fill="none" />
        <path d="M79 92 C70 76 56 70 40 72" stroke={leafDark} strokeWidth="3" fill="none" />
        <path d="M80 86 C92 70 106 64 122 66" stroke={leafDark} strokeWidth="3" fill="none" />
      </g>
      <path d="M74 40 C56 36 50 18 62 8 C76 14 80 28 74 40 Z" fill={leaf} />
      <path d="M40 72 C26 80 12 72 10 58 C24 52 36 58 40 72 Z" fill={leafDark} />
      <path d="M122 66 C134 76 150 70 152 56 C138 50 126 54 122 66 Z" fill={leaf} />
      <path d="M78 64 C64 52 66 36 78 30 C88 42 88 56 78 64 Z" fill={leafDark} opacity="0.9" />
      <path
        d="M96 76 C104 62 120 60 130 70 C120 82 106 84 96 76 Z"
        fill={leafDark}
        opacity="0.85"
      />
      <path d="M62 84 C50 74 34 76 28 88 C40 96 54 94 62 84 Z" fill={leaf} opacity="0.9" />
      <path
        d="M48 104 H112 L104 142 C103 145 100 147 97 147 H63 C60 147 57 145 56 142 Z"
        fill="color-mix(in oklab, var(--hc-food) 70%, white)"
      />
      <rect
        x="44"
        y="98"
        width="72"
        height="12"
        rx="6"
        fill="color-mix(in oklab, var(--hc-food) 82%, black)"
      />
    </svg>
  )
}
