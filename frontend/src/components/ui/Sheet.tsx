import { X } from 'lucide-react'
import { useEffect, useId, useRef, type ReactNode } from 'react'
import { BareTiles } from './bare'

type Props = { open: boolean; onClose: () => void; title: string; children: ReactNode }

/**
 * A popup for things that do not need to be on the main screen. A bottom sheet on phones,
 * a centred panel on larger screens. Built on <dialog>: Escape closes it, focus stays
 * inside, and the page behind is inert. The content is only rendered while open.
 */
export default function Sheet({ open, onClose, title, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  // The dialog's own "close" event also fires when the app closes it on purpose (open turned
  // false, e.g. to open another sheet). Only a close the user made should call onClose.
  const wanted = useRef(open)
  useEffect(() => {
    wanted.current = open
  }, [open])

  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (open && !d.open) {
      if (typeof d.showModal === 'function') d.showModal()
      else d.setAttribute('open', '') // jsdom
    } else if (!open && d.open) {
      if (typeof d.close === 'function') d.close()
      else d.removeAttribute('open')
    }
  }, [open])

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onClose={() => wanted.current && onClose()}
      onCancel={onClose}
      onClick={(e) => e.target === ref.current && onClose()} // a tap outside the panel
      className="surface-strong mx-auto mb-0 mt-auto max-h-[88dvh] w-full max-w-none overflow-y-auto rounded-t-[1.75rem] p-0 text-slate-900 sm:m-auto sm:max-w-xl sm:rounded-[1.75rem]"
      style={open ? { animation: 'rise 0.25s ease-out both' } : undefined}
    >
      {open && (
        <div className="p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] sm:p-6">
          <div className="mb-4 flex items-center justify-between gap-3">
            <h2 id={titleId} className="text-lg font-semibold tracking-tight">
              {title}
            </h2>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close"
              className="grid size-9 place-items-center rounded-full text-slate-500 hover:bg-slate-900/5 hover:text-slate-900"
            >
              <X className="size-5" aria-hidden="true" />
            </button>
          </div>
          <BareTiles.Provider value>{children}</BareTiles.Provider>
        </div>
      )}
    </dialog>
  )
}
