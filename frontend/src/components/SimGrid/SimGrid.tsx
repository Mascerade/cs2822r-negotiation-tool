import { Link } from 'react-router-dom'
import type { Experiment } from '../../api/caseTypes'
import { outcomeLabel, profileOf, strategyOf } from '../../lib/caseHelpers'
import { cx } from '../../lib/cx'
import { useCaseContext } from '../../state/CaseContext'
import styles from './SimGrid.module.scss'

function tone(e: Experiment): string {
  if (e.status === 'error') return 'bad'
  if (e.status !== 'complete' || !e.outcome) return 'neutral'
  return e.outcome.end_reason === 'agreement' ? 'good' : e.outcome.end_reason === 'walk_away' ? 'bad' : 'neutral'
}

function statusText(e: Experiment, maxRounds: number): string {
  switch (e.status) {
    case 'queued':
      return 'Waiting'
    case 'running':
      return e.current_round ? `Round ${e.current_round} of ${maxRounds}` : 'Starting'
    case 'complete':
      return outcomeLabel(e.outcome)
    case 'stopped':
      return 'Stopped'
    case 'error':
      return 'Failed'
  }
}

export function SimGrid({ experiments }: { experiments: Experiment[] }) {
  const { data } = useCaseContext()
  const max = data.settings.max_rounds
  return (
    <ul className={styles['sim-grid']}>
      {experiments.map((e) => {
        const progress = e.status === 'complete' ? 1 : Math.min(1, e.current_round / max)
        const body = (
          <>
            <span className={styles['sim-grid__strategy']}>{strategyOf(data, e)?.name ?? 'Strategy'}</span>
            <span className={styles['sim-grid__profile']}>vs {profileOf(data, e)?.label ?? 'counterpart'}</span>
            <span className={styles['sim-grid__bar']} aria-hidden="true">
              <span className={styles['sim-grid__fill']} style={{ transform: `scaleX(${progress})` }} />
            </span>
            <span className={cx(styles['sim-grid__status'], styles[`sim-grid__status--${tone(e)}`])}>
              {e.status === 'running' && <span className={styles['sim-grid__live']} aria-hidden="true" />}
              {statusText(e, max)}
            </span>
          </>
        )
        return (
          <li key={e.id}>
            {e.run_id ? (
              <Link className={styles['sim-grid__tile']} to={`/cases/${data.id}/sims/${e.run_id}`}>
                {body}
              </Link>
            ) : (
              <div className={cx(styles['sim-grid__tile'], styles['sim-grid__tile--idle'])}>{body}</div>
            )}
          </li>
        )
      })}
    </ul>
  )
}
