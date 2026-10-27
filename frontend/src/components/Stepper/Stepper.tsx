import { Link } from 'react-router-dom'
import { STAGES, type Stage } from '../../api/caseTypes'
import { cx } from '../../lib/cx'
import styles from './Stepper.module.scss'

const LABEL: Record<Stage, string> = { explore: 'Explore', learn: 'Learn', strategize: 'Strategize' }

interface Props {
  caseId: string
  /** How far the case has got. Later steps are locked. */
  stage: Stage
  /** The step on screen. */
  viewing: Stage
}

/** 1 · 2 · 3 progress. Finished steps can be revisited; future steps can't be opened. */
export function Stepper({ caseId, stage, viewing }: Props) {
  const reached = STAGES.indexOf(stage)
  return (
    <ol className={styles.stepper} aria-label="Progress">
      {STAGES.map((step, i) => {
        const state = i < reached ? 'done' : i === reached ? 'current' : 'locked'
        const content = (
          <>
            <span className={styles.stepper__dot} aria-hidden="true">
              {state === 'done' ? (
                <svg viewBox="0 0 12 12">
                  <path d="M2.5 6.2 5 8.5l4.5-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              ) : (
                i + 1
              )}
            </span>
            <span className={styles.stepper__label}>{LABEL[step]}</span>
          </>
        )
        return (
          <li
            key={step}
            className={cx(styles.stepper__step, styles[`stepper__step--${state}`], step === viewing && styles['stepper__step--viewing'])}
            aria-current={step === viewing ? 'step' : undefined}
          >
            {state === 'locked' || step === viewing ? (
              <span className={styles.stepper__item}>{content}</span>
            ) : (
              <Link className={styles.stepper__item} to={`/cases/${caseId}/${step}`}>
                {content}
              </Link>
            )}
          </li>
        )
      })}
    </ol>
  )
}
