import { useCallback, useEffect, useReducer } from 'react'
import { api } from './client'
import { TERMINAL_STATUSES, type RoleKey, type Run, type RunEvent } from './types'

export interface StreamingMessage {
  role: RoleKey
  round: number
  text: string
}

export interface RunView {
  run: Run | null
  streaming: StreamingMessage | null
  /** Rounds whose cost has been finalized (a round_cost event arrived). */
  closedRounds: number[]
  warnings: string[]
  loadError: string | null
  live: boolean
}

type Action =
  | { type: 'loaded'; run: Run; live: boolean }
  | { type: 'load_failed'; message: string }
  | { type: 'event'; event: RunEvent }

const initial: RunView = { run: null, streaming: null, closedRounds: [], warnings: [], loadError: null, live: false }

/** A live run is rebuilt from the full event log, so start from its setup only. */
function blankFrom(run: Run): Run {
  return {
    ...run,
    status: 'running',
    end_reason: null,
    current_round: 0,
    transcript: [],
    pending_proposal: null,
    agreement_terms: null,
    debriefs: {},
    analysis: null,
    costs: [],
    cost_summary: {
      total_usd: 0,
      by_agent: { a: 0, b: 0, observer: 0 },
      by_phase: { turn: 0, debrief: 0, observer: 0 },
      by_round: [],
      cache_savings_usd: 0,
    },
    error: null,
  }
}

function applyEvent(view: RunView, event: RunEvent): RunView {
  const run = view.run
  if (!run) return view
  switch (event.type) {
    case 'status':
      return { ...view, run: { ...run, status: event.status, end_reason: event.end_reason ?? run.end_reason } }
    case 'round_start':
      return { ...view, run: { ...run, current_round: event.round } }
    case 'message_start':
      return { ...view, streaming: { role: event.role, round: event.round, text: '' } }
    case 'token':
      return view.streaming ? { ...view, streaming: { ...view.streaming, text: view.streaming.text + event.text } } : view
    case 'message_end':
      return {
        ...view,
        streaming: null,
        run: { ...run, transcript: [...run.transcript, event.entry], pending_proposal: event.pending_proposal },
      }
    case 'message_discarded':
      return { ...view, streaming: null }
    case 'coach_note':
      return { ...view, run: { ...run, transcript: [...run.transcript, event.entry] } }
    case 'cost':
      return { ...view, run: { ...run, costs: [...run.costs, event.entry], cost_summary: event.summary } }
    case 'round_cost':
      return {
        ...view,
        closedRounds: [...view.closedRounds, event.round_cost.round],
        run: { ...run, cost_summary: event.summary },
      }
    case 'ended':
      return { ...view, run: { ...run, end_reason: event.end_reason, agreement_terms: event.agreement_terms } }
    case 'debrief':
      return { ...view, run: { ...run, debriefs: { ...run.debriefs, [event.role]: event.debrief } } }
    case 'analysis':
      return { ...view, run: { ...run, analysis: event.analysis } }
    case 'warning':
      return { ...view, warnings: [...view.warnings, event.message] }
    case 'error':
      return { ...view, run: { ...run, error: event.message } }
    case 'done':
      return { ...view, live: false }
  }
}

function reducer(view: RunView, action: Action): RunView {
  switch (action.type) {
    case 'loaded': {
      const closedRounds = action.live ? [] : action.run.cost_summary.by_round.map((r) => r.round)
      return {
        ...initial,
        run: action.live ? blankFrom(action.run) : action.run,
        closedRounds,
        live: action.live,
      }
    }
    case 'load_failed':
      return { ...initial, loadError: action.message }
    case 'event':
      return applyEvent(view, action.event)
  }
}

/**
 * Load a run and, while it is in progress, follow its event stream.
 * Finished runs are rendered straight from the saved record.
 */
export function useRun(runId: string | undefined, onFinished?: () => void): RunView & { refresh: () => void } {
  const [view, dispatch] = useReducer(reducer, initial)
  const [reloadKey, bumpReload] = useReducer((n: number) => n + 1, 0)

  useEffect(() => {
    if (!runId) return
    let cancelled = false
    let source: EventSource | null = null

    api
      .getRun(runId)
      .then((run) => {
        if (cancelled) return
        const live = !TERMINAL_STATUSES.includes(run.status)
        dispatch({ type: 'loaded', run, live })
        if (!live) return
        source = new EventSource(api.eventsUrl(runId))
        source.onmessage = (message) => {
          const event = JSON.parse(message.data) as RunEvent
          dispatch({ type: 'event', event })
          if (event.type === 'done') {
            source?.close()
            // Swap in the canonical saved record.
            api.getRun(runId).then((final) => {
              if (!cancelled) dispatch({ type: 'loaded', run: final, live: false })
            })
            onFinished?.()
          }
        }
        source.onerror = () => {
          // The run may have been lost (e.g. server restart). EventSource retries on its own;
          // if the run is no longer live, fall back to the saved record.
          if (source?.readyState === EventSource.CLOSED) {
            api.getRun(runId).then((final) => {
              if (!cancelled) dispatch({ type: 'loaded', run: final, live: false })
            })
          }
        }
      })
      .catch((error: Error) => {
        if (!cancelled) dispatch({ type: 'load_failed', message: error.message })
      })

    return () => {
      cancelled = true
      source?.close()
    }
    // onFinished is intentionally excluded; it is a notification callback.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId, reloadKey])

  const refresh = useCallback(() => bumpReload(), [])
  return { ...view, refresh }
}
