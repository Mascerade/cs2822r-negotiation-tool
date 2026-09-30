import type { RoleKey, Run, RunStatus } from '../../api/types'
import { cx } from '../../lib/cx'
import { CostMeter } from '../CostMeter/CostMeter'
import styles from './RunHeader.module.scss'

interface Props {
  run: Run
  busy: boolean
  onPause: () => void
  onResume: () => void
  onStop: () => void
}

const STATUS_TEXT: Record<RunStatus, string> = {
  running: 'Negotiating',
  pausing: 'Pausing after this message',
  paused: 'Paused',
  debriefing: 'Agents are writing their debriefs',
  analyzing: 'Observer is analyzing',
  complete: 'Finished',
  error: 'Failed',
}

export function RunHeader({ run, busy, onPause, onResume, onStop }: Props) {
  const { setup } = run
  const names: Record<RoleKey, string> = { a: setup.roles.a.name, b: setup.roles.b.name }
  const negotiating = run.status === 'running' || run.status === 'pausing' || run.status === 'paused'

  return (
    <header className={styles['run-header']}>
      <div className={styles['run-header__sides']}>
        {(['a', 'b'] as const).map((side) => (
          <span
            key={side}
            className={cx(
              styles['run-header__side'],
              styles[`run-header__side--${side}`],
              side === setup.role_of_interest && styles['run-header__side--starred'],
            )}
          >
            {side === setup.role_of_interest && (
              <span className={styles['run-header__star']} aria-label="Your role">
                ★
              </span>
            )}
            {names[side]}
          </span>
        ))}
      </div>

      <div className={styles['run-header__progress']}>
        <span className={cx(styles['run-header__status'], styles[`run-header__status--${run.status}`])}>
          {STATUS_TEXT[run.status]}
        </span>
        {run.current_round > 0 && (
          <span className={styles['run-header__round']}>
            Round {run.current_round} of {setup.max_rounds}
          </span>
        )}
      </div>

      <div className={styles['run-header__controls']}>
        <CostMeter summary={run.cost_summary} entries={run.costs} names={names} />
        {negotiating && (
          <>
            {run.status === 'paused' || run.status === 'pausing' ? (
              <button type="button" className={styles['run-header__resume']} onClick={onResume} disabled={busy}>
                Resume
              </button>
            ) : (
              <button type="button" className={styles['run-header__pause']} onClick={onPause} disabled={busy}>
                Pause
              </button>
            )}
            <button type="button" className={styles['run-header__stop']} onClick={onStop} disabled={busy}>
              Stop and analyze
            </button>
          </>
        )}
      </div>
    </header>
  )
}
