import { useState } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import type { EndReason, RunListItem, RunStatus } from '../../api/types'
import { cx } from '../../lib/cx'
import { formatDate, formatUsd } from '../../lib/format'
import styles from './HistorySidebar.module.scss'

interface Props {
  runs: RunListItem[]
  error: string | null
  onDelete: (id: string) => Promise<void>
  onNavigate?: () => void
}

const OUTCOME: Record<EndReason, string> = {
  agreement: 'Deal reached',
  walk_away: 'Walked away',
  max_rounds: 'Out of rounds',
  stopped: 'Stopped early',
  error: 'Failed',
}

const IN_PROGRESS: Partial<Record<RunStatus, string>> = {
  running: 'In progress',
  pausing: 'In progress',
  paused: 'Paused',
  debriefing: 'Being analyzed',
  analyzing: 'Being analyzed',
}

function statusLabel(run: RunListItem): string {
  if (run.status === 'error') return 'Failed'
  return IN_PROGRESS[run.status] ?? (run.end_reason ? OUTCOME[run.end_reason] : 'Finished')
}

export function HistorySidebar({ runs, error, onDelete, onNavigate }: Props) {
  const [confirming, setConfirming] = useState<string | null>(null)
  const navigate = useNavigate()

  return (
    <nav className={styles['history']} aria-label="Past negotiations">
      <Link to="/" className={styles['history__new']} onClick={onNavigate}>
        New negotiation
      </Link>

      <h2 className={styles['history__heading']}>Past negotiations</h2>
      {error && <p className={styles['history__error']}>{error}</p>}
      {!error && runs.length === 0 && (
        <p className={styles['history__empty']}>Your finished negotiations will be listed here.</p>
      )}

      <ul className={styles['history__list']}>
        {runs.map((run) => {
          const star = run.role_of_interest
          const live = run.status in IN_PROGRESS
          return (
            <li key={run.id} className={styles['history__item']}>
              <NavLink
                to={`/runs/${run.id}`}
                onClick={onNavigate}
                className={({ isActive }) => cx(styles['history__link'], isActive && styles['history__link--active'])}
              >
                <span className={styles['history__names']}>
                  <span className={cx(styles['history__name'], star === 'a' && styles['history__name--starred'])}>
                    {run.role_names.a}
                  </span>
                  <span className={styles['history__versus']}>and</span>
                  <span className={cx(styles['history__name'], star === 'b' && styles['history__name--starred'])}>
                    {run.role_names.b}
                  </span>
                </span>
                <span className={styles['history__meta']}>
                  <span className={cx(styles['history__status'], live && styles['history__status--live'])}>
                    {statusLabel(run)}
                  </span>
                  <span className={styles['history__cost']}>{formatUsd(run.total_usd)}</span>
                </span>
                <span className={styles['history__date']}>{formatDate(run.created_at)}</span>
              </NavLink>
              <div className={styles['history__actions']}>
                <button
                  type="button"
                  className={styles['history__action']}
                  onClick={() => {
                    navigate(`/?from=${run.id}`)
                    onNavigate?.()
                  }}
                >
                  Reuse setup
                </button>
                {!live &&
                  (confirming === run.id ? (
                    <>
                      <button
                        type="button"
                        className={cx(styles['history__action'], styles['history__action--danger'])}
                        onClick={() => onDelete(run.id).finally(() => setConfirming(null))}
                      >
                        Confirm delete
                      </button>
                      <button type="button" className={styles['history__action']} onClick={() => setConfirming(null)}>
                        Keep
                      </button>
                    </>
                  ) : (
                    <button type="button" className={styles['history__action']} onClick={() => setConfirming(run.id)}>
                      Delete
                    </button>
                  ))}
              </div>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
