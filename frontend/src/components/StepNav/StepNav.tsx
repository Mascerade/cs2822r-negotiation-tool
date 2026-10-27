import { NavLink } from 'react-router-dom'
import { cx } from '../../lib/cx'
import styles from './StepNav.module.scss'

interface Props {
  caseId: string
  unlocked: boolean
}

const STEPS = [
  { path: '', label: 'Explore' },
  { path: 'learn', label: 'Learn' },
  { path: 'strategize', label: 'Strategize' },
]

export function StepNav({ caseId, unlocked }: Props) {
  return (
    <nav className={styles['step-nav']} aria-label="Steps">
      {STEPS.map((step, i) =>
        i > 0 && !unlocked ? (
          <span key={step.label} className={cx(styles['step-nav__item'], styles['step-nav__item--locked'])} title="Available after exploring">
            {step.label}
          </span>
        ) : (
          <NavLink
            key={step.label}
            end
            to={`/cases/${caseId}${step.path ? `/${step.path}` : ''}`}
            className={({ isActive }) => cx(styles['step-nav__item'], isActive && styles['step-nav__item--active'])}
          >
            {step.label}
          </NavLink>
        ),
      )}
    </nav>
  )
}
