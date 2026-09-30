import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { otherRole, type RoleKey } from '../api/types'
import { useRun } from '../api/useRun'
import { AnalysisReport } from '../components/AnalysisReport/AnalysisReport'
import { ChatThread } from '../components/ChatThread/ChatThread'
import { CoachNoteComposer } from '../components/CoachNoteComposer/CoachNoteComposer'
import { CostBreakdown } from '../components/CostBreakdown/CostBreakdown'
import { DebriefPanel } from '../components/DebriefPanel/DebriefPanel'
import { RunHeader } from '../components/RunHeader/RunHeader'
import { cx } from '../lib/cx'
import styles from './RunPage.module.scss'

type Tab = 'negotiation' | 'analysis'

interface Props {
  onRunChanged: () => void
}

export function RunPage({ onRunChanged }: Props) {
  const { runId } = useParams()
  const view = useRun(runId, onRunChanged)
  const { run, streaming, closedRounds, warnings, loadError, live } = view
  const [tab, setTab] = useState<Tab>('negotiation')
  const [busy, setBusy] = useState(false)
  const [controlError, setControlError] = useState<string | null>(null)
  const initialTabSet = useRef<string | null>(null)

  // Opening a finished run from history goes straight to the analysis.
  useEffect(() => {
    if (!run || initialTabSet.current === run.id) return
    initialTabSet.current = run.id
    setTab(!live && run.analysis ? 'analysis' : 'negotiation')
  }, [run, live])

  if (loadError) {
    return (
      <div className={styles['run-page__message']}>
        <h1 className={styles['run-page__message-title']}>Couldn't open this negotiation</h1>
        <p>{loadError}</p>
        <Link to="/" className={styles['run-page__message-link']}>
          Start a new negotiation
        </Link>
      </div>
    )
  }
  if (!run) return <div className={styles['run-page__message']}>Loading…</div>

  const names: Record<RoleKey, string> = { a: run.setup.roles.a.name, b: run.setup.roles.b.name }
  const focus = run.setup.role_of_interest
  const wrapUp = run.status === 'debriefing' || run.status === 'analyzing'
  const analysisAvailable = wrapUp || run.status === 'complete' || run.status === 'error'

  const control = async (action: () => Promise<unknown>) => {
    if (!runId) return
    setBusy(true)
    setControlError(null)
    try {
      await action()
    } catch (e) {
      setControlError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={styles['run-page']}>
      <RunHeader
        run={run}
        busy={busy}
        onPause={() => control(() => api.pause(runId!))}
        onResume={() => control(() => api.resume(runId!))}
        onStop={() => control(() => api.stop(runId!))}
      />

      <div className={styles['run-page__tabs']} role="tablist" aria-label="Views">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'negotiation'}
          className={cx(styles['run-page__tab'], tab === 'negotiation' && styles['run-page__tab--active'])}
          onClick={() => setTab('negotiation')}
        >
          Negotiation
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'analysis'}
          disabled={!analysisAvailable}
          className={cx(styles['run-page__tab'], tab === 'analysis' && styles['run-page__tab--active'])}
          onClick={() => setTab('analysis')}
          title={analysisAvailable ? undefined : 'Available once the negotiation ends'}
        >
          Analysis
          {run.analysis && tab !== 'analysis' && <span className={styles['run-page__tab-dot']} aria-label="ready" />}
        </button>
      </div>

      <div className={styles['run-page__body']}>
        {(controlError || run.error) && (
          <p className={styles['run-page__error']} role="alert">
            {controlError ?? run.error}
          </p>
        )}
        {warnings.map((w, i) => (
          <p key={i} className={styles['run-page__warning']}>
            {w}
          </p>
        ))}

        {tab === 'negotiation' ? (
          <>
            <ChatThread run={run} streaming={streaming} closedRounds={closedRounds} />
            {run.status === 'paused' && (
              <CoachNoteComposer
                names={names}
                defaultTarget={focus}
                onSend={async (target, text) => {
                  await api.addNote(runId!, target, text)
                }}
                onResume={() => control(() => api.resume(runId!))}
              />
            )}
            {analysisAvailable && (
              <div className={styles['run-page__handoff']}>
                {run.analysis ? (
                  <button type="button" className={styles['run-page__handoff-button']} onClick={() => setTab('analysis')}>
                    Read the observer's analysis
                  </button>
                ) : wrapUp ? (
                  <p className={styles['run-page__handoff-status']}>
                    {run.status === 'debriefing'
                      ? 'Both agents are writing private debriefs for the observer…'
                      : 'The observer is reviewing the transcript, the debriefs and every document…'}
                  </p>
                ) : null}
              </div>
            )}
          </>
        ) : (
          <div className={styles['run-page__analysis']}>
            {run.analysis ? (
              <AnalysisReport analysis={run.analysis} focusName={names[focus]} counterpartName={names[otherRole(focus)]} />
            ) : (
              <p className={styles['run-page__pending']}>
                {wrapUp
                  ? 'The observer is still working. This page updates when the analysis is ready.'
                  : 'No analysis for this run.'}
              </p>
            )}

            {(run.debriefs.a || run.debriefs.b) && (
              <section className={styles['run-page__debriefs']} aria-labelledby="debriefs-title">
                <h3 id="debriefs-title" className={styles['run-page__section-title']}>
                  In their own words
                </h3>
                <p className={styles['run-page__section-lede']}>
                  After the session, each agent told the observer, privately, what it was really doing.
                </p>
                <div className={styles['run-page__debrief-grid']}>
                  <DebriefPanel side="a" name={names.a} debrief={run.debriefs.a} />
                  <DebriefPanel side="b" name={names.b} debrief={run.debriefs.b} />
                </div>
              </section>
            )}

            <CostBreakdown summary={run.cost_summary} entries={run.costs} names={names} />
          </div>
        )}
      </div>
    </div>
  )
}
