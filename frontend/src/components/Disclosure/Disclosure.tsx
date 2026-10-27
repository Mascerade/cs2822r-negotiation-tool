import { useId, useState, type ReactNode } from 'react'
import { cx } from '../../lib/cx'
import styles from './Disclosure.module.scss'

interface Props {
  title: ReactNode
  /** Short text shown next to the title when collapsed (e.g. a count). */
  meta?: ReactNode
  defaultOpen?: boolean
  children: ReactNode
}

export function Disclosure({ title, meta, defaultOpen = false, children }: Props) {
  const [open, setOpen] = useState(defaultOpen)
  const id = useId()
  return (
    <section className={cx(styles.disclosure, open && styles['disclosure--open'])}>
      <button
        type="button"
        className={styles.disclosure__header}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((v) => !v)}
      >
        <span className={styles.disclosure__title}>{title}</span>
        {meta && <span className={styles.disclosure__meta}>{meta}</span>}
        <svg className={styles.disclosure__chevron} viewBox="0 0 12 12" aria-hidden="true">
          <path d="M4 2.5 7.5 6 4 9.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      </button>
      {open && (
        <div id={id} className={styles.disclosure__body}>
          {children}
        </div>
      )}
    </section>
  )
}
