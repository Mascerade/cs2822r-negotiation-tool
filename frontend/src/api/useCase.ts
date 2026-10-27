import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './client'
import type { Case, CaseEvent } from './caseTypes'

export interface CaseView {
  data: Case | null
  loadError: string | null
  warnings: string[]
  /** Refetch now; resolves once the new record is in state. */
  refresh: () => Promise<void>
}

const REFETCH_DELAY_MS = 150

/**
 * Load a case and follow its event stream. Events say *that* something changed; the hook
 * refetches the case (coalescing bursts) so the canonical record is always what renders.
 * Round progress for running simulations is patched in directly to avoid a refetch per round.
 */
export function useCase(caseId: string | undefined): CaseView {
  // State is tagged with the case it belongs to, so switching cases never shows stale data.
  const [loaded, setLoaded] = useState<{ id: string; data: Case } | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [warnings, setWarnings] = useState<{ id: string; list: string[] }>({ id: '', list: [] })
  const timer = useRef<number | null>(null)
  // The case currently on screen; responses for any other case are dropped.
  const activeId = useRef(caseId)
  const data = loaded && loaded.id === caseId ? loaded.data : null
  const setData = useCallback(
    (update: (current: Case) => Case) =>
      setLoaded((current) => (current ? { ...current, data: update(current.data) } : current)),
    [],
  )

  const fetchNow = useCallback((): Promise<void> => {
    if (!caseId) return Promise.resolve()
    return api
      .getCase(caseId)
      .then((c) => {
        if (activeId.current !== caseId) return
        setLoaded({ id: caseId, data: c })
        setLoadError(null)
      })
      .catch((e: Error) => {
        if (activeId.current === caseId) setLoadError(e.message)
      })
  }, [caseId])

  const scheduleFetch = useCallback(() => {
    if (timer.current !== null) return
    timer.current = window.setTimeout(() => {
      timer.current = null
      void fetchNow()
    }, REFETCH_DELAY_MS)
  }, [fetchNow])

  useEffect(() => {
    if (!caseId) return
    activeId.current = caseId
    void fetchNow()
    const source = new EventSource(api.caseEventsUrl(caseId))
    source.onmessage = (message) => {
      const event = JSON.parse(message.data) as CaseEvent
      if (event.type === 'sim_progress') {
        setData((current) => ({
          ...current,
          experiments: current.experiments.map((e) =>
            e.id === event.experiment_id ? { ...e, current_round: event.round } : e,
          ),
        }))
        return
      }
      if (event.type === 'warning')
        setWarnings((w) => ({ id: caseId, list: w.id === caseId ? [...w.list, event.message] : [event.message] }))
      scheduleFetch()
    }
    return () => {
      source.close()
      if (timer.current !== null) window.clearTimeout(timer.current)
      timer.current = null
    }
  }, [caseId, fetchNow, scheduleFetch, setData])

  return { data, loadError, warnings: warnings.id === caseId ? warnings.list : [], refresh: fetchNow }
}
