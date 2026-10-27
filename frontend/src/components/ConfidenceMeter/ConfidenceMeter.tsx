import { useEffect, useRef, useState } from 'react'
import type { Confidence } from '../../api/caseTypes'
import { cx } from '../../lib/cx'
import styles from './ConfidenceMeter.module.scss'

/** Five bars for how much to trust a claim. Tap for the reason. */
export function ConfidenceMeter({ confidence }: { confidence: Confidence }) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open])

  const flagged = confidence.band === 'flagged'
  const filled = flagged ? 0 : Math.max(1, Math.round((confidence.score ?? 0) / 20))
  const label = flagged ? 'Conflicts with your documents' : `Confidence ${confidence.score} of 100`

  return (
    <span ref={ref} className={styles.meter}>
      <button
        type="button"
        className={cx(styles.meter__button, styles[`meter__button--${confidence.band}`])}
        aria-label={label}
        aria-expanded={open}
        onClick={(e) => {
          e.stopPropagation()
          setOpen((v) => !v)
        }}
      >
        {flagged ? (
          <span className={styles.meter__flag}>!</span>
        ) : (
          Array.from({ length: 5 }, (_, i) => <span key={i} className={cx(styles.meter__bar, i < filled && styles['meter__bar--on'])} />)
        )}
        {confidence.early_read && <span className={styles.meter__early}>early</span>}
      </button>
      {open && (
        <span className={styles.meter__popover} role="dialog">
          <strong>{flagged ? 'Conflicts with your documents' : `${confidence.score}/100`}</strong>
          <span>{confidence.explanation}</span>
        </span>
      )}
    </span>
  )
}
