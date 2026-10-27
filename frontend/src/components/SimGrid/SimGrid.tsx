import { Link } from 'react-router-dom'
import type { Experiment } from '../../api/caseTypes'
import { outcomeLabel, outcomeTone, profileOf, strategyOf } from '../../lib/caseHelpers'
import { cx } from '../../lib/cx'
import { useCaseContext } from '../../state/CaseContext'
import styles from './SimGrid.module.scss'

const R = 22
const C = 2 * Math.PI * R

function Ring({ e, maxRounds }: { e: Experiment; maxRounds: number }) {
  const tone = outcomeTone(e)
  const progress = e.status === 'complete' || e.status === 'error' ? 1 : e.status === 'running' ? Math.max(0.06, e.current_round / maxRounds) : 0
  const glyph = { deal: '✓', walk: '✕', none: '–', error: '!', live: e.current_round ? String(e.current_round) : '', idle: '' }[tone]
  return (
    <span className={cx(styles['sim-grid__ring'], styles[`sim-grid__ring--${tone}`])}>
      <svg viewBox="0 0 52 52" aria-hidden="true">
        <circle cx="26" cy="26" r={R} className={styles['sim-grid__track']} />
        <circle
          cx="26"
          cy="26"
          r={R}
          className={styles['sim-grid__arc']}
          strokeDasharray={C}
          strokeDashoffset={C * (1 - progress)}
          transform="rotate(-90 26 26)"
        />
      </svg>
      <span className={styles['sim-grid__glyph']}>{glyph}</span>
    </span>
  )
}

export function SimGrid({ experiments }: { experiments: Experiment[] }) {
  const { data } = useCaseContext()
  return (
    <ul className={styles['sim-grid']}>
      {experiments.map((e) => {
        const strategy = strategyOf(data, e)?.name ?? 'Strategy'
        const label = `${strategy} vs ${profileOf(data, e)?.label ?? 'counterpart'}${e.outcome ? `: ${outcomeLabel(e.outcome)}` : ''}`
        const body = (
          <>
            <Ring e={e} maxRounds={data.settings.max_rounds} />
            <span className={styles['sim-grid__name']}>{strategy}</span>
            <span className={styles['sim-grid__vs']}>vs {profileOf(data, e)?.label}</span>
          </>
        )
        return (
          <li key={e.id}>
            {e.run_id ? (
              <Link className={styles['sim-grid__tile']} to={`/cases/${data.id}/sims/${e.run_id}`} title={label}>
                {body}
              </Link>
            ) : (
              <span className={cx(styles['sim-grid__tile'], styles['sim-grid__tile--idle'])} title={label}>
                {body}
              </span>
            )}
          </li>
        )
      })}
    </ul>
  )
}
