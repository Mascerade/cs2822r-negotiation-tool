import { cx } from '../../lib/cx'
import type { LivePersonaState } from '../../lib/live'
import styles from './PersonaBars.module.scss'

/** Who the counterpart sounds like, as shares across the prepared guesses plus any new one. */
export function PersonaBars({ personas, leader }: { personas: LivePersonaState[]; leader: string | null }) {
  const ordered = personas.slice().sort((a, b) => b.share - a.share)
  const top = ordered.find((p) => p.id === leader)
  return (
    <div className={styles.personas}>
      <ul className={styles.personas__list}>
        {ordered.map((p) => (
          <li key={p.id} className={cx(styles.personas__row, p.id === leader && styles['personas__row--lead'])}>
            <span className={styles.personas__name}>
              {p.label}
              {p.inferred && <span className={styles.personas__new}>New</span>}
            </span>
            <span className={styles.personas__track} aria-hidden="true">
              <span
                className={cx(styles.personas__fill, p.inferred && styles['personas__fill--new'])}
                style={{ width: `${Math.round(p.share * 100)}%` }}
              />
            </span>
            <span className={styles.personas__pct}>{Math.round(p.share * 100)}%</span>
          </li>
        ))}
      </ul>
      {top?.quote && (
        <figure className={styles.personas__quote}>
          <blockquote>“{shorten(top.quote)}”</blockquote>
          <figcaption>{top.summary}</figcaption>
        </figure>
      )}
    </div>
  )
}

function shorten(text: string, max = 150): string {
  if (text.length <= max) return text
  return `${text.slice(0, max).replace(/[\s,.;:]+\S*$/, '')}…`
}
