import type { ReactNode } from 'react'

type Props = {
  main: ReactNode
  sub?: ReactNode
  aside?: ReactNode
  actions?: ReactNode
  /** Optional icon or badge on the left */
  lead?: ReactNode
}

/**
 * Two lines that work from 375px up:  [lead]  main ........ aside
 *                                             sub ........ actions
 */
export default function ListRow({ main, sub, aside, actions, lead }: Props) {
  return (
    <li className="-mx-3 flex items-center gap-3 rounded-2xl px-3 py-2.5 transition hover:bg-slate-900/[0.03]">
      {lead && <span className="shrink-0">{lead}</span>}
      <div className="grid min-w-0 flex-1 grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-3 gap-y-0.5">
        <span className="break-words text-[15px] font-medium text-slate-900">{main}</span>
        <span className="text-right text-[15px] font-semibold tabular-nums text-slate-900">
          {aside}
        </span>
        <span className="break-words text-xs text-slate-500">{sub}</span>
        <span className="-mr-1 flex justify-end">{actions}</span>
      </div>
    </li>
  )
}
