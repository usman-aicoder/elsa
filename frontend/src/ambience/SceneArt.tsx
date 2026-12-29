/** Draws the built-in wallpapers described in scenes.ts. */
import { memo, type ReactNode } from 'react'
import type { Period } from './period'
import { H, mix, sceneById, SKIES, W, type SceneId, type Sky } from './scenes'

// ---- shapes ------------------------------------------------------------------------------

function random(seed: number) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

type Pt = [number, number]
const r1 = (n: number) => Math.round(n * 10) / 10

/** Smooth curve through the points (quadratic curves via midpoints), closed to the bottom. */
function smoothFill(pts: Pt[]): string {
  let d = `M${r1(pts[0][0])},${r1(pts[0][1])}`
  for (let i = 1; i < pts.length - 1; i++) {
    const [x, y] = pts[i]
    const [nx, ny] = pts[i + 1]
    d += `Q${r1(x)},${r1(y)} ${r1((x + nx) / 2)},${r1((y + ny) / 2)}`
  }
  const last = pts[pts.length - 1]
  return `${d}L${r1(last[0])},${r1(last[1])}L${W + 40},${H}L-40,${H}Z`
}

function sharpFill(pts: Pt[]): string {
  return `M${pts.map(([x, y]) => `${r1(x)},${r1(y)}`).join('L')}L${W + 40},${H}L-40,${H}Z`
}

type Curve = (x: number) => number

function rolling(rnd: () => number, base: number, amp: number): Curve {
  const ph = [rnd(), rnd(), rnd()].map((v) => v * Math.PI * 2)
  const f = [1 + rnd() * 0.8, 2.5 + rnd() * 2, 6 + rnd() * 4].map((v) => (v * Math.PI * 2) / W)
  return (x) =>
    base -
    amp * (0.58 * Math.sin(x * f[0] + ph[0]) + 0.3 * Math.sin(x * f[1] + ph[1]) +
      0.12 * Math.sin(x * f[2] + ph[2])) // prettier-ignore
}

function duneCurve(rnd: () => number, base: number, amp: number): Curve {
  const p1 = rnd() * Math.PI * 2
  const p2 = rnd() * Math.PI * 2
  const f1 = ((1.4 + rnd() * 0.8) * Math.PI * 2) / W
  const f2 = ((0.6 + rnd() * 0.4) * Math.PI * 2) / W
  // 1 - |sin| has sharp crests and soft hollows, like wind-blown sand
  return (x) =>
    base -
    amp * (0.75 * (1 - Math.abs(Math.sin(x * f1 + p1))) ** 1.6 + 0.25 * Math.sin(x * f2 + p2))
}

const sample = (curve: Curve, step = 20): Pt[] => {
  const pts: Pt[] = []
  for (let x = -40; x <= W + 40; x += step) pts.push([x, curve(x)])
  return pts
}

function peakPoints(rnd: () => number, base: number, amp: number, count: number): Pt[] {
  let pts: Pt[] = []
  let x = -80
  let high = rnd() > 0.5
  while (x < W + 80) {
    pts.push([x, high ? base - amp * (0.55 + 0.45 * rnd()) : base - amp * (0.1 + 0.2 * rnd())])
    x += (W / count / 2) * (0.6 + 0.8 * rnd())
    high = !high
  }
  // Midpoint displacement: rugged ridgelines instead of plain triangles
  let rough = amp * 0.16
  for (let pass = 0; pass < 3; pass++) {
    const next: Pt[] = []
    for (let i = 0; i < pts.length - 1; i++) {
      const [ax, ay] = pts[i]
      const [bx, by] = pts[i + 1]
      next.push(pts[i], [(ax + bx) / 2, (ay + by) / 2 + (rnd() - 0.5) * 2 * rough])
    }
    next.push(pts[pts.length - 1])
    pts = next
    rough /= 2
  }
  return pts
}

function trees(rnd: () => number, curve: Curve, scale: number): string {
  let d = ''
  for (let x = -20; x < W + 20; x += (7 + rnd() * 12) * scale) {
    const h = (22 + rnd() * 40) * scale
    const w = h * (0.26 + rnd() * 0.1)
    const y = curve(x) + 4 * scale
    d += `M${r1(x - w / 2)},${r1(y)}L${r1(x)},${r1(y - h)}L${r1(x + w / 2)},${r1(y)}Z`
  }
  return d
}

function landColour(land: string, sky: Sky, depth: number): string {
  const lit = mix(mix(land, sky.light, sky.lightAmt), '#05070f', sky.shade)
  return mix(lit, sky.haze, depth)
}

function Water({ top, sky, id }: { top: number; sky: Sky; id: string }) {
  const rnd = random(top)
  const lines: ReactNode[] = []
  for (let i = 0; i < 46; i++) {
    const y = top + 6 + (H - top) * rnd() ** 1.4
    const w = 20 + rnd() * 90 * (1 + (y - top) / 200)
    lines.push(
      <rect
        key={i}
        x={r1(rnd() * W)}
        y={r1(y)}
        width={r1(w)}
        height={1.6}
        rx={0.8}
        fill={sky.stars ? '#c8d3f0' : '#ffffff'}
        opacity={0.12 + rnd() * 0.18}
      />,
    )
  }
  const { body } = sky
  const glints: ReactNode[] = []
  if (body.y < top) {
    for (let i = 0; i < 12; i++) {
      const y = top + 8 + i * 13 + rnd() * 6
      glints.push(
        <rect
          key={i}
          x={r1(body.x - (body.r * (1.2 - i * 0.05)) / 1)}
          y={r1(y)}
          width={r1(body.r * 2.4 * (1 - i * 0.05))}
          height={2.2}
          rx={1.1}
          fill={body.glow}
          opacity={0.5 - i * 0.035}
        />,
      )
    }
  }
  return (
    <g>
      <defs>
        <linearGradient id={`${id}-water`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={mix(sky.horizon, sky.mid, 0.25)} />
          <stop offset="1" stopColor={mix(sky.top, '#05070f', sky.shade * 0.5 + 0.12)} />
        </linearGradient>
      </defs>
      <rect x={-40} y={top} width={W + 80} height={H - top} fill={`url(#${id}-water)`} />
      {lines}
      {glints}
    </g>
  )
}

function Clouds({ sky, seed }: { sky: Sky; seed: number }) {
  if (!sky.clouds) return null
  const rnd = random(seed * 101)
  const clouds: ReactNode[] = []
  for (let c = 0; c < 5; c++) {
    const cx = rnd() * W
    const cy = 90 + rnd() * 330
    const s = 0.6 + rnd() * 0.9
    clouds.push(
      <g key={c} opacity={sky.clouds.opacity * (0.55 + rnd() * 0.45)}>
        <ellipse cx={cx} cy={cy} rx={170 * s} ry={15 * s} fill={sky.clouds.color} />
        <ellipse
          cx={cx + 50 * s}
          cy={cy - 10 * s}
          rx={95 * s}
          ry={13 * s}
          fill={sky.clouds.color}
        />
        <ellipse cx={cx - 70 * s} cy={cy + 8 * s} rx={110 * s} ry={9 * s} fill={sky.clouds.color} />
      </g>,
    )
  }
  return <g>{clouds}</g>
}

function Stars({ seed }: { seed: number }) {
  const rnd = random(seed * 977)
  const stars: ReactNode[] = []
  for (let i = 0; i < 110; i++) {
    const twinkle = rnd() < 0.15
    stars.push(
      <circle
        key={i}
        cx={r1(rnd() * W)}
        cy={r1(rnd() ** 1.3 * 620)}
        r={r1(0.6 + rnd() * 1.3)}
        fill="#ffffff"
        opacity={r1(0.35 + rnd() * 0.6)}
        style={
          twinkle
            ? { animation: `twinkle ${3 + rnd() * 4}s ease-in-out ${rnd() * 4}s infinite` }
            : undefined
        }
      />,
    )
  }
  return <g>{stars}</g>
}

function Birds({ seed, x, y }: { seed: number; x: number; y: number }) {
  const rnd = random(seed * 31)
  let d = ''
  for (let i = 0; i < 4; i++) {
    const bx = x + (rnd() - 0.5) * 220
    const by = y + (rnd() - 0.5) * 90
    const s = 5 + rnd() * 5
    d += `M${r1(bx - s)},${r1(by - s * 0.4)}Q${r1(bx - s * 0.4)},${r1(by - s * 0.6)} ${r1(bx)},${r1(by)}Q${r1(bx + s * 0.4)},${r1(by - s * 0.6)} ${r1(bx + s)},${r1(by - s * 0.4)}`
  }
  return <path d={d} fill="none" stroke="#3b3f52" strokeWidth={1.6} opacity={0.45} />
}

type Props = { scene: SceneId | string; period: Period; className?: string; idPrefix?: string }

/** The landscape as an SVG that fills its box, anchored to the bottom (sky is cropped first). */
export const SceneArt = memo(function SceneArt({
  scene: sceneId,
  period,
  className = '',
  idPrefix = 'bg',
}: Props) {
  const scene = sceneById(sceneId)
  const sky = SKIES[period]
  const id = `${idPrefix}-${scene.id}-${period}`
  const rnd = random(scene.seed)
  const land = scene.layers.filter((l) => l.kind !== 'water')
  let landIndex = 0
  const { body } = sky

  const layers = scene.layers.map((layer, i) => {
    if (layer.kind === 'water') return <Water key={i} top={layer.top} sky={sky} id={id} />
    const depth = land.length > 1 ? ((land.length - 1 - landIndex) / (land.length - 1)) * 0.8 : 0
    landIndex++
    const colour = landColour(layer.land ?? scene.land, sky, depth)
    // Each layer is lit from above: a touch lighter at its crest, its own colour lower down
    const gid = `${id}-l${i}`
    const fill = `url(#${gid})`
    const shading = (
      <linearGradient
        id={gid}
        gradientUnits="userSpaceOnUse"
        x1="0"
        y1={layer.base - layer.amp}
        x2="0"
        y2={layer.base + 140}
      >
        <stop offset="0" stopColor={mix(colour, sky.haze, 0.1)} />
        <stop offset="1" stopColor={colour} />
      </linearGradient>
    )
    if (layer.kind === 'peaks') {
      return (
        <g key={i}>
          <defs>{shading}</defs>
          <path d={sharpFill(peakPoints(rnd, layer.base, layer.amp, layer.count))} fill={fill} />
        </g>
      )
    }
    const curve =
      layer.kind === 'dunes'
        ? duneCurve(rnd, layer.base, layer.amp)
        : rolling(rnd, layer.base, layer.amp)
    const ground = smoothFill(sample(curve))
    return (
      <g key={i}>
        <defs>{shading}</defs>
        <path
          d={layer.kind === 'forest' ? ground + trees(rnd, curve, layer.scale) : ground}
          fill={fill}
        />
      </g>
    )
  })

  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      preserveAspectRatio="xMidYMax slice"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <linearGradient id={`${id}-sky`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={sky.top} />
          <stop offset="0.5" stopColor={sky.mid} />
          <stop offset="0.75" stopColor={sky.horizon} />
        </linearGradient>
        <radialGradient id={`${id}-glow`}>
          <stop offset="0" stopColor={body.glow} stopOpacity={body.moon ? 0.35 : 0.75} />
          <stop offset="1" stopColor={body.glow} stopOpacity={0} />
        </radialGradient>
      </defs>
      <rect x={-40} y={-40} width={W + 80} height={H + 80} fill={`url(#${id}-sky)`} />
      {sky.stars && <Stars seed={scene.seed} />}
      <circle cx={body.x} cy={body.y} r={body.r * (body.moon ? 4 : 6)} fill={`url(#${id}-glow)`} />
      <circle cx={body.x} cy={body.y} r={body.r} fill={body.color} />
      {body.moon && (
        <circle
          cx={body.x + body.r * 0.42}
          cy={body.y - body.r * 0.22}
          r={body.r * 0.86}
          fill={mix(sky.top, sky.mid, Math.min(1, body.y / (H * 0.5)))}
          opacity={0.9}
        />
      )}
      <Clouds sky={sky} seed={scene.seed} />
      {sky.birds && <Birds seed={scene.seed} x={body.x - 260} y={body.y - 170} />}
      {layers}
    </svg>
  )
})
