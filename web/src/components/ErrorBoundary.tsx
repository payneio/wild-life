import { Component, type ErrorInfo, type ReactNode } from "react"
import { AlertTriangle, Copy, RotateCw } from "lucide-react"

/**
 * The last thing between a render error and a white screen.
 *
 * There was nothing here. A single throw anywhere in 38k lines of SPA unmounted
 * the whole tree, leaving a blank page with no message, no route back, and
 * nothing written down — the same failure shape as a cron job exiting 22 into a
 * journal nobody reads. For a tool you open at 7am with half your attention,
 * "the app is dead and won't say why" is the worst available outcome.
 *
 * Self-hosted and single-user, so there is no error service to report to and
 * inventing one would be a worse answer than the honest one: say what broke,
 * make it copyable, and offer the two ways out. `resetKey` (the pathname) means
 * navigating away clears it, so one bad record does not poison the session.
 */
interface Props {
  children: ReactNode
  /** Changing this clears the error — pass the pathname to reset on navigation. */
  resetKey?: string
  /** Shown instead of the default copy when the whole shell is what failed. */
  scope?: string
}

interface State {
  error: Error | null
  info: string | null
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null, info: null }

  static getDerivedStateFromError(error: Error): Partial<State> {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // React logs this too, but only in development builds — and the whole point
    // is that a production failure leaves a trace someone can read.
    console.error("[wild-life] render error", error, info.componentStack)
    this.setState({ info: info.componentStack ?? null })
  }

  componentDidUpdate(prev: Props): void {
    if (this.state.error && prev.resetKey !== this.props.resetKey) {
      this.setState({ error: null, info: null })
    }
  }

  private report(): string {
    const { error, info } = this.state
    return [
      `${error?.name ?? "Error"}: ${error?.message ?? "unknown"}`,
      `at ${window.location.pathname}${window.location.search}`,
      error?.stack ?? "",
      info ?? "",
    ]
      .filter(Boolean)
      .join("\n\n")
  }

  render(): ReactNode {
    const { error } = this.state
    if (!error) return this.props.children

    return (
      <div className="mx-auto max-w-2xl py-10">
        <div className="rounded-xl border border-red-200 bg-red-50/60 p-5">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 shrink-0 text-red-600" size={20} />
            <div className="min-w-0 flex-1">
              <h2 className="text-base font-semibold text-red-900">
                {this.props.scope ?? "This page"} stopped working
              </h2>
              <p className="mt-1 text-sm text-red-800">
                Nothing you were looking at was saved or lost by this — it is a
                display failure. The details are below; everything else still works.
              </p>

              <pre className="mt-3 max-h-56 overflow-auto rounded-lg bg-white/80 p-3 text-xs leading-relaxed text-red-900">
                {this.report()}
              </pre>

              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => void navigator.clipboard?.writeText(this.report())}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-red-300 bg-white px-3 py-1.5 text-sm font-medium text-red-800 transition hover:bg-red-100"
                >
                  <Copy size={15} /> Copy details
                </button>
                <button
                  type="button"
                  onClick={() => window.location.reload()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-red-300 bg-white px-3 py-1.5 text-sm font-medium text-red-800 transition hover:bg-red-100"
                >
                  <RotateCw size={15} /> Reload
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    )
  }
}
