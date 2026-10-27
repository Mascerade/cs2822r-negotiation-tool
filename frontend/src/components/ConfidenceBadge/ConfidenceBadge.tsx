import { useEffect, useRef, useState } from 'react'
import type { Confidence } from '../../api/caseTypes'
import { cx } from '../../lib/cx'
import styles from './ConfidenceBadge.module.scss'

const LABEL = { high: 'High', medium: 'Medium', low: 'Low', flagged: 'Conflicts with your materials' }

export function ConfidenceBadge({ confidence }: { confidence: Confidence }) {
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

  const { band, score } = confidence
  return (
    <span ref={ref} className={styles['confidence']}>
      <button
        type="button"
        className={cx(styles['confidence__badge'], styles[`confidence__badge--${band}`])}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        {band === 'flagged' ? LABEL.flagged : `${LABEL[band]} · ${score}`}
        {confidence.early_read && band !== 'flagged' && <span className={styles['confidence__early']}>early read</span>}
      </button>
      {open && (
        <span className={styles['confidence__popover']} role="dialog">
          <span className={styles['confidence__why']}>Why this score</span>
          <span className={styles['confidence__text']}>{confidence.explanation}</span>
          {confidence.n > 0 && (
            <span className={styles['confidence__meter']} aria-hidden="true">
              {Array.from({ length: confidence.n }, (_, i) => (
                <span
                  key={i}
                  className={cx(styles['confidence__dot'], i < confidence.k && styles['confidence__dot--on'])}
                />
              ))}
            </span>
          )}
          <span className={styles['confidence__fine']}>
            Simulations alone top out at 80. Agreement between runs of the same model is weaker evidence than your
            documents.
          </span>
        </span>
      )}
    </span>
  )
}
