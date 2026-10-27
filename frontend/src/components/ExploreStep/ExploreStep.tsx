import { useState } from 'react'
import { api } from '../../api/client'
import { useCaseContext } from '../../state/CaseContext'
import { CaseReview } from '../CaseReview/CaseReview'
import { ExploreResults } from '../ExploreResults/ExploreResults'
import { PhaseLoader } from '../PhaseLoader/PhaseLoader'
import { SimGrid } from '../SimGrid/SimGrid'
import styles from './ExploreStep.module.scss'

function Simulating() {
  const { data, refresh } = useCaseContext()
  const [stopping, setStopping] = useState(false)
  const done = data.experiments.filter((e) => ['complete', 'error', 'stopped'].includes(e.status)).length
  return (
    <div className={styles['explore-step']}>
      <h1 className={styles['explore-step__title']}>Simulating</h1>
      <p className={styles['explore-step__count']}>
        {done} of {data.experiments.length}
      </p>
      <div className={styles['explore-step__bar']} aria-hidden="true">
        <span style={{ transform: `scaleX(${data.experiments.length ? done / data.experiments.length : 0})` }} />
      </div>
      <SimGrid experiments={data.experiments} />
      <button
        type="button"
        className={styles['explore-step__stop']}
        disabled={stopping}
        onClick={async () => {
          setStopping(true)
          await api.stopExplore(data.id).catch(() => undefined)
          refresh()
        }}
      >
        {stopping ? 'Stopping…' : 'Stop and use what’s done'}
      </button>
    </div>
  )
}

export function ExploreStep() {
  const { data, refresh } = useCaseContext()
  const [retrying, setRetrying] = useState(false)

  switch (data.status) {
    case 'analyzing':
      return <PhaseLoader title={`Reading ${data.documents.length} documents`} />
    case 'designing':
      return <PhaseLoader title="Designing experiments" />
    case 'synthesizing':
      return <PhaseLoader title="Drawing conclusions" />
    case 'simulating':
      return <Simulating />
    case 'error':
      return (
        <PhaseLoader title="Something went wrong" detail={data.error ?? undefined} still>
          <button
            type="button"
            className={styles['explore-step__retry']}
            disabled={retrying}
            onClick={async () => {
              setRetrying(true)
              await api.retry(data.id).catch(() => undefined)
              refresh()
              setRetrying(false)
            }}
          >
            Try again
          </button>
        </PhaseLoader>
      )
    case 'ready':
      return <CaseReview />
    case 'explored':
      return <ExploreResults />
  }
}
