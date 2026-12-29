import { Component, type ReactNode } from 'react'

type Props = { label: string; children: ReactNode }

/** One broken tile or page shows a short message instead of blanking the whole app. */
export default class ErrorBoundary extends Component<Props, { error: Error | null }> {
  state = { error: null as Error | null }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  componentDidCatch(error: Error) {
    console.error(`${this.props.label} failed:`, error)
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div role="alert" className="surface rounded-[1.75rem] p-5 text-sm text-slate-700">
        <p className="font-medium text-slate-900">{this.props.label} could not be shown.</p>
        <p className="mt-1">
          If the Pi was just updated, reload the page. If not, the Pi may need updating too (git
          pull and restart).
        </p>
        <p className="mt-2 font-mono text-xs text-slate-500">{this.state.error.message}</p>
      </div>
    )
  }
}
