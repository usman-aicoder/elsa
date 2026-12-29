import { fireEvent, render } from '@testing-library/react'
import Sheet from './Sheet'

describe('Sheet', () => {
  it('reports a close the user made, but not one the app made to open another sheet', () => {
    const onClose = vi.fn()
    const { container, rerender } = render(
      <Sheet open onClose={onClose} title="Sara">
        <p>details</p>
      </Sheet>,
    )
    const dialog = container.querySelector('dialog')!
    fireEvent(dialog, new Event('close')) // e.g. Escape
    expect(onClose).toHaveBeenCalledTimes(1)

    rerender(
      <Sheet open={false} onClose={onClose} title="Sara">
        <p>details</p>
      </Sheet>,
    )
    fireEvent(dialog, new Event('close')) // the browser's echo of closing it on purpose
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})
