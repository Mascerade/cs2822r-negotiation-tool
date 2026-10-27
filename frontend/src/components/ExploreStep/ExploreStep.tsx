import { useState } from 'react'
import { api } from '../../api/client'
import { parties } from '../../lib/caseHelpers'
import { useCaseContext } from '../../state/CaseContext'
import { CaseReview } from '../CaseReview/CaseReview'
import { ExploreResults } from '../ExploreResults/ExploreResults'
import { PhaseLoader } from '../PhaseLoader/PhaseLoader'
import { SimGrid } from '../SimGrid/SimGrid'
import styles from './ExploreStep.module.scss'

function Progress() {
  const { data, refresh } = useCaseContext()
  const [stopping, setStopping] = useState(false)
  const them = parties(data)?.them.name ?? 'the other side'
  const done = data.experiments.filter((e) => ['complete', 'error', 'stopped'].includes(e.status)).length

  if (data.status === 'designing') {
    return (
      <PhaseLoader
        title="Designing experiments"
        detail={`Writing several strategies for you, and several guesses about what ${them} privately wants.`}
      />
    )
  }
  if (data.status === 'synthesizing') {
    return <PhaseLoader title="Drawing conclusions" detail="Reading every transcript and debrief side by side." />
  }
  return (
    <div className={styles['explore-step']}>
      <header className={styles['explore-step__header']}>
        <div>
          <h1 className={styles['explore-step__title']}>Playing it out</h1>
          <p className={styles['explore-step__lede']}>
            {done} of {data.experiments.length} done. Open any to watch, or just wait.
          </p>
        </div>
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
      </header>
      <SimGrid experiments={data.experiments} />
    </div>
  )
}

export function ExploreStep() {
  const { data, refresh } = useCaseContext()
  const [retrying, setRetrying] = useState(false)

  switch (data.status) {
    case 'analyzing':
      return (
        <PhaseLoader
          title="Reading your materials"
          detail={`${data.documents.length} documents. Working out who's who, what's true, and what's only rumor.`}
        />
      )
    case 'error':
      return (
        <div className={styles['explore-step__error']}>
          <h1 className={styles['explore-step__title']}>Something went wrong</h1>
          <p className={styles['explore-step__lede']}>{data.error}</p>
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
        </div>
      )
    case 'ready':
      return <CaseReview />
    case 'explored':
      return <ExploreResults />
    default:
      return <Progress />
  }
}
