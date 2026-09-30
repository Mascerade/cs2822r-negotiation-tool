import { useId } from 'react'
import type { RoleConfig, RoleKey } from '../../api/types'
import { cx } from '../../lib/cx'
import styles from './RoleCard.module.scss'

interface Props {
  side: RoleKey
  role: RoleConfig
  counterpartName: string
  isInterest: boolean
  onChange: (field: keyof RoleConfig, value: string) => void
  onStar: () => void
}

const PRIVATE_FIELDS: Array<{ field: keyof RoleConfig; label: string; placeholder: string }> = [
  {
    field: 'goals',
    label: 'Goals and priorities',
    placeholder: 'What this side wants most, in order of importance.',
  },
  {
    field: 'red_lines',
    label: 'Red lines and walk-away alternative',
    placeholder: 'Leave blank and the agent will infer these from its documents.',
  },
  {
    field: 'style',
    label: 'Negotiating style',
    placeholder: 'For example: cooperative but firm, stalls for time, opens aggressively.',
  },
]

export function RoleCard({ side, role, counterpartName, isInterest, onChange, onStar }: Props) {
  const id = useId()
  const sideLabel = side === 'a' ? 'Side A' : 'Side B'
  const displayName = role.name.trim() || sideLabel

  return (
    <section
      className={cx(styles['role-card'], styles[`role-card--side-${side}`], isInterest && styles['role-card--starred'])}
      aria-labelledby={`${id}-name`}
    >
      <header className={styles['role-card__header']}>
        <span className={styles['role-card__side']}>{sideLabel}</span>
        <button
          type="button"
          className={cx(styles['role-card__star'], isInterest && styles['role-card__star--active'])}
          aria-pressed={isInterest}
          onClick={onStar}
          title={isInterest ? 'You will play this role' : 'Mark as the role you will play'}
        >
          <svg viewBox="0 0 20 20" aria-hidden="true" className={styles['role-card__star-icon']}>
            <path d="M10 1.8l2.47 5.2 5.7.72-4.18 3.94 1.06 5.64L10 14.54 4.95 17.3l1.06-5.64L1.83 7.72l5.7-.72z" />
          </svg>
          {isInterest ? 'You play this role' : 'I play this role'}
        </button>
      </header>

      <div className={styles['role-card__field']}>
        <label className={styles['role-card__label']} htmlFor={`${id}-name`}>
          Name
        </label>
        <input
          id={`${id}-name`}
          className={cx(styles['role-card__input'], styles['role-card__input--name'])}
          value={role.name}
          placeholder={side === 'a' ? 'e.g. Food Without Borders' : 'e.g. Camp Commander'}
          onChange={(e) => onChange('name', e.target.value)}
          maxLength={120}
          required
        />
      </div>

      <div className={styles['role-card__field']}>
        <label className={styles['role-card__label']} htmlFor={`${id}-description`}>
          Who they are
        </label>
        <textarea
          id={`${id}-description`}
          className={styles['role-card__input']}
          rows={2}
          value={role.description}
          placeholder="A public one-liner. Both sides see this."
          onChange={(e) => onChange('description', e.target.value)}
        />
      </div>

      <fieldset className={styles['role-card__private']}>
        <legend className={styles['role-card__private-legend']}>
          Private brief
          <span className={styles['role-card__private-hint']}>
            Only {displayName} sees this, not {counterpartName || 'the other side'}. All optional.
          </span>
        </legend>
        {PRIVATE_FIELDS.map(({ field, label, placeholder }) => (
          <div className={styles['role-card__field']} key={field}>
            <label className={styles['role-card__label']} htmlFor={`${id}-${field}`}>
              {label}
            </label>
            <textarea
              id={`${id}-${field}`}
              className={styles['role-card__input']}
              rows={2}
              value={role[field]}
              placeholder={placeholder}
              onChange={(e) => onChange(field, e.target.value)}
            />
          </div>
        ))}
      </fieldset>
    </section>
  )
}
