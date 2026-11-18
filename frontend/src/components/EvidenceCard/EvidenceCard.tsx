import { Link } from 'react-router-dom'
import { outcomeLabel } from '../../lib/caseHelpers'
import { cx } from '../../lib/cx'
import type { Evidence } from '../../lib/evidence'
import { useCaseContext } from '../../state/CaseContext'
import styles from './EvidenceCard.module.scss'

/** What a set of runs shows and doesn't. `runs` adds the list of tests it rests on. */
export function EvidenceCard({ evidence, runs = false, compact = false }: { evidence: Evidence; runs?: boolean; compact?: boolean }) {
  const { data } = useCaseContext()
  return (
    <div className={cx(styles.evidence, compact && styles['evidence--compact'])}>
      {runs && evidence.runs.length > 0 && (
        <ul className={styles.evidence__runs}>
          {evidence.runs.map(({ exp, profile, tone }) => (
            <li key={exp.id}>
              <span className={cx(styles.evidence__dot, styles[`evidence__dot--${tone}`])} aria-hidden="true" />
              {exp.run_id ? (
                <Link to={`/cases/${data.id}/sims/${exp.run_id}`}>{profile?.label ?? 'Unknown counterpart'}</Link>
              ) : (
                <span>{profile?.label ?? 'Unknown counterpart'}</span>
              )}
              <span className={styles.evidence__outcome}>
                {exp.outcome ? `${outcomeLabel(exp.outcome)} · r${exp.outcome.rounds}` : exp.status === 'error' ? 'Failed' : '…'}
              </span>
            </li>
          ))}
        </ul>
      )}
      <div className={styles.evidence__columns}>
        <section>
          <h4 className={cx(styles.evidence__label, styles['evidence__label--can'])}>Can say</h4>
          <ul className={styles.evidence__lines}>
            {evidence.canSay.length ? evidence.canSay.map((line) => <li key={line}>{line}</li>) : <li>Nothing yet.</li>}
          </ul>
        </section>
        <section>
          <h4 className={cx(styles.evidence__label, styles['evidence__label--cant'])}>Can't say</h4>
          <ul className={styles.evidence__lines}>
            {evidence.cantSay.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  )
}
