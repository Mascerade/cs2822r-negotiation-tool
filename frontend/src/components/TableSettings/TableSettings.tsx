import { useId, useState } from 'react'
import type { RoleKey } from '../../api/types'
import { cx } from '../../lib/cx'
import { formatUsd } from '../../lib/format'
import { MAX_ROUNDS, MIN_ROUNDS } from '../../state/setupDraft'
import styles from './TableSettings.module.scss'

interface Props {
  names: Record<RoleKey, string>
  openingRole: RoleKey
  maxRounds: number
  estimatedCost: number
  onOpeningChange: (role: RoleKey) => void
  onRoundsChange: (value: number) => void
}

export function TableSettings({ names, openingRole, maxRounds, estimatedCost, onOpeningChange, onRoundsChange }: Props) {
  const id = useId()
  // Let the field hold partial input while typing; commit (and clamp) on blur or Enter.
  const [draftRounds, setDraftRounds] = useState<string | null>(null)
  const commitRounds = () => {
    if (draftRounds !== null && draftRounds.trim() && Number.isFinite(Number(draftRounds))) {
      onRoundsChange(Number(draftRounds))
    }
    setDraftRounds(null)
  }

  return (
    <div className={styles['table-settings']}>
      <fieldset className={styles['table-settings__group']}>
        <legend className={styles['table-settings__label']}>Who opens</legend>
        <div className={styles['table-settings__toggle']}>
          {(['a', 'b'] as const).map((role) => (
            <label
              key={role}
              className={cx(
                styles['table-settings__option'],
                styles[`table-settings__option--side-${role}`],
                openingRole === role && styles['table-settings__option--selected'],
              )}
            >
              <input
                type="radio"
                name={`${id}-opening`}
                className={styles['table-settings__radio']}
                checked={openingRole === role}
                onChange={() => onOpeningChange(role)}
              />
              {names[role]}
            </label>
          ))}
        </div>
      </fieldset>

      <div className={styles['table-settings__group']}>
        <label className={styles['table-settings__label']} htmlFor={`${id}-rounds`}>
          Maximum rounds
        </label>
        <div className={styles['table-settings__stepper']}>
          <button
            type="button"
            className={styles['table-settings__step']}
            onClick={() => onRoundsChange(maxRounds - 1)}
            disabled={maxRounds <= MIN_ROUNDS}
            aria-label="Fewer rounds"
          >
            −
          </button>
          <input
            id={`${id}-rounds`}
            type="number"
            inputMode="numeric"
            min={MIN_ROUNDS}
            max={MAX_ROUNDS}
            className={styles['table-settings__number']}
            value={draftRounds ?? String(maxRounds)}
            onChange={(e) => setDraftRounds(e.target.value)}
            onBlur={commitRounds}
            onKeyDown={(e) => e.key === 'Enter' && commitRounds()}
          />
          <button
            type="button"
            className={styles['table-settings__step']}
            onClick={() => onRoundsChange(maxRounds + 1)}
            disabled={maxRounds >= MAX_ROUNDS}
            aria-label="More rounds"
          >
            +
          </button>
        </div>
        <p className={styles['table-settings__hint']}>
          Each side speaks once per round. It can end sooner on a deal or a walkout.
        </p>
      </div>

      <div className={styles['table-settings__estimate']}>
        <span className={styles['table-settings__estimate-value']}>about {formatUsd(estimatedCost)}</span>
        <span className={styles['table-settings__hint']}>
          Rough cost if it runs every round, including the observer's analysis.
        </span>
      </div>
    </div>
  )
}
