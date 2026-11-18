import { useCallback, useMemo, useState } from 'react'
import { Link, Navigate, useParams } from 'react-router-dom'
import { STAGES, caseTotalUsd, type Stage } from '../api/caseTypes'
import { useCase } from '../api/useCase'
import { AppShell } from '../components/AppShell/AppShell'
import { DocumentSheet } from '../components/DocumentSheet/DocumentSheet'
import { ExploreStep } from '../components/ExploreStep/ExploreStep'
import { LearnStep } from '../components/LearnStep/LearnStep'
import { LiveSession } from '../components/LiveSession/LiveSession'
import { Stepper } from '../components/Stepper/Stepper'
import { StrategizeStep } from '../components/StrategizeStep/StrategizeStep'
import { parties } from '../lib/caseHelpers'
import { formatUsd } from '../lib/format'
import { CaseContext } from '../state/CaseContext'
import styles from './CasePage.module.scss'

export function CasePage() {
  const { caseId, step } = useParams()
  const { data, loadError, warnings, refresh } = useCase(caseId)
  const [openDoc, setOpenDoc] = useState<{ id: string; quote?: string | null } | null>(null)

  const openDocument = useCallback((id: string, quote?: string | null) => setOpenDoc({ id, quote }), [])
  const context = useMemo(() => (data ? { data, refresh, openDocument } : null), [data, refresh, openDocument])

  if (loadError && !data) {
    return (
      <AppShell>
        <div className={styles['case-page__message']}>
          <h1>Couldn't open this case</h1>
          <Link to="/">Back to start</Link>
        </div>
      </AppShell>
    )
  }
  if (!data || !context) return <AppShell>{null}</AppShell>

  // The flow is guided: a step ahead of the case's stage redirects to where the case is.
  // A live session belongs to Strategize: it opens once the case gets there.
  const live = step === 'live'
  const viewing = (live ? 'strategize' : step) as Stage | undefined
  if (!viewing || !STAGES.includes(viewing) || STAGES.indexOf(viewing) > STAGES.indexOf(data.stage)) {
    return <Navigate to={`/cases/${data.id}/${data.stage}`} replace />
  }

  const doc = openDoc ? data.documents.find((d) => d.id === openDoc.id) : undefined
  const names = parties(data)
  const ownerLabel = (owner: string) =>
    owner === 'shared' ? 'Shared' : owner === data.user_side ? 'Only you' : `Only ${names?.them.name ?? 'them'}`
  const total = caseTotalUsd(data)

  return (
    <CaseContext.Provider value={context}>
      <AppShell
        center={data.model ? <Stepper caseId={data.id} stage={data.stage} viewing={viewing} /> : null}
        right={total > 0 ? <span className={styles['case-page__cost']}>{formatUsd(total)}</span> : null}
      >
        {warnings.length > 0 && <p className={styles['case-page__warning']}>{warnings[warnings.length - 1]}</p>}
        {live ? <LiveSession /> : viewing === 'learn' ? <LearnStep /> : viewing === 'strategize' ? <StrategizeStep /> : <ExploreStep />}
        {doc && (
          <DocumentSheet doc={doc} quote={openDoc?.quote} ownerLabel={ownerLabel(doc.owner)} onClose={() => setOpenDoc(null)} />
        )}
      </AppShell>
    </CaseContext.Provider>
  )
}
