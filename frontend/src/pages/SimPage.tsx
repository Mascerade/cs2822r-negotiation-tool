import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Case } from '../api/caseTypes'
import type { RoleKey } from '../api/types'
import { useRun } from '../api/useRun'
import { AppShell } from '../components/AppShell/AppShell'
import { ChatThread } from '../components/ChatThread/ChatThread'
import { CoachNoteComposer } from '../components/CoachNoteComposer/CoachNoteComposer'
import { DebriefPanel } from '../components/DebriefPanel/DebriefPanel'
import { RunHeader } from '../components/RunHeader/RunHeader'
import styles from './SimPage.module.scss'

/** One simulation's transcript, live or finished. Pausing and coaching work as in v1. */
export function SimPage() {
  const { caseId, runId } = useParams()
  const { run, streaming, closedRounds, warnings, loadError } = useRun(runId)
  const [caseData, setCaseData] = useState<Case | null>(null)
  const [busy, setBusy] = useState(false)
  const [controlError, setControlError] = useState<string | null>(null)

  useEffect(() => {
    if (caseId) api.getCase(caseId).then(setCaseData).catch(() => setCaseData(null))
  }, [caseId])

  const experiment = caseData?.experiments.find((e) => e.run_id === runId)
  const strategy = caseData?.strategies.find((s) => s.id === experiment?.strategy_id)
  const profile = caseData?.profiles.find((p) => p.id === experiment?.profile_id)

  const control = async (action: () => Promise<unknown>) => {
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

  const back = (
    <Link to={`/cases/${caseId}`} className={styles['sim-page__back']}>
      ‹ {caseData?.model?.title ?? 'Back'}
    </Link>
  )

  if (loadError) {
    return (
      <AppShell right={back}>
        <p className={styles['sim-page__message']}>{loadError}</p>
      </AppShell>
    )
  }
  if (!run) return <AppShell right={back}>{null}</AppShell>

  const names: Record<RoleKey, string> = { a: run.setup.roles.a.name, b: run.setup.roles.b.name }

  return (
    <AppShell right={back}>
      <div className={styles['sim-page']}>
        {strategy && profile && (
          <div className={styles['sim-page__experiment']}>
            <p className={styles['sim-page__eyebrow']}>Simulation {experiment!.id.slice(1)}</p>
            <h1 className={styles['sim-page__title']}>
              {strategy.name} <span className={styles['sim-page__vs']}>vs</span> {profile.label}
            </h1>
            <p className={styles['sim-page__lede']}>
              {strategy.summary} The other side is played as: {profile.summary}
            </p>
          </div>
        )}
        <RunHeader
          run={run}
          busy={busy}
          onPause={() => control(() => api.pause(runId!))}
          onResume={() => control(() => api.resume(runId!))}
          onStop={() => control(() => api.stop(runId!))}
        />
        {(controlError || run.error) && <p className={styles['sim-page__error']}>{controlError ?? run.error}</p>}
        {warnings.map((w, i) => (
          <p key={i} className={styles['sim-page__warning']}>
            {w}
          </p>
        ))}
        <ChatThread run={run} streaming={streaming} closedRounds={closedRounds} />
        {run.status === 'paused' && (
          <CoachNoteComposer
            names={names}
            defaultTarget="a"
            onSend={async (target, text) => {
              await api.addNote(runId!, target, text)
            }}
            onResume={() => control(() => api.resume(runId!))}
          />
        )}
        {(run.debriefs.a || run.debriefs.b) && (
          <section className={styles['sim-page__debriefs']}>
            <h2 className={styles['sim-page__section-title']}>In their own words</h2>
            <p className={styles['sim-page__lede']}>Afterwards, each side said privately what it was really doing.</p>
            <div className={styles['sim-page__debrief-grid']}>
              <DebriefPanel side="a" name={names.a} debrief={run.debriefs.a} />
              <DebriefPanel side="b" name={names.b} debrief={run.debriefs.b} />
            </div>
          </section>
        )}
      </div>
    </AppShell>
  )
}
