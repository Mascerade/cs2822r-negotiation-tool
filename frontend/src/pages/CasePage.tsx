import { useCallback, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { caseTotalUsd } from '../api/caseTypes'
import { useCase } from '../api/useCase'
import { AppShell } from '../components/AppShell/AppShell'
import { DocumentSheet } from '../components/DocumentSheet/DocumentSheet'
import { ExploreStep } from '../components/ExploreStep/ExploreStep'
import { LearnStep } from '../components/LearnStep/LearnStep'
import { StepNav } from '../components/StepNav/StepNav'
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
          <p>{loadError}</p>
          <Link to="/">Back to start</Link>
        </div>
      </AppShell>
    )
  }
  if (!data || !context) return <AppShell>{null}</AppShell>

  const doc = openDoc ? data.documents.find((d) => d.id === openDoc.id) : undefined
  const names = parties(data)
  const ownerLabel = (owner: string) =>
    owner === 'shared' ? 'Shared' : owner === data.user_side ? 'Only you' : `Only ${names?.them.name ?? 'them'}`
  const total = caseTotalUsd(data)

  return (
    <CaseContext.Provider value={context}>
      <AppShell
        center={<StepNav caseId={data.id} unlocked={data.status === 'explored'} />}
        right={total > 0 ? <span className={styles['case-page__cost']}>{formatUsd(total)}</span> : null}
      >
        {warnings.length > 0 && (
          <div className={styles['case-page__warnings']}>
            {warnings.map((w, i) => (
              <p key={i}>{w}</p>
            ))}
          </div>
        )}
        {step === 'learn' ? <LearnStep /> : step === 'strategize' ? <StrategizeStep /> : <ExploreStep />}
        {doc && (
          <DocumentSheet doc={doc} quote={openDoc?.quote} ownerLabel={ownerLabel(doc.owner)} onClose={() => setOpenDoc(null)} />
        )}
      </AppShell>
    </CaseContext.Provider>
  )
}
