import { useEffect, type ReactNode } from 'react'
import styles from './Sheet.module.scss'

interface Props {
  title: string
  subtitle?: string
  onClose: () => void
  children: ReactNode
}

/** A panel that slides in from the right. Details live here instead of on the page. */
export function Sheet({ title, subtitle, onClose, children }: Props) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className={styles.sheet} role="dialog" aria-modal="true" aria-label={title}>
      <button type="button" className={styles.sheet__scrim} aria-label="Close" onClick={onClose} />
      <aside className={styles.sheet__panel}>
        <header className={styles.sheet__header}>
          <div>
            <h2 className={styles.sheet__title}>{title}</h2>
            {subtitle && <p className={styles.sheet__subtitle}>{subtitle}</p>}
          </div>
          <button type="button" className={styles.sheet__close} onClick={onClose} aria-label="Close">
            <svg viewBox="0 0 14 14" aria-hidden="true">
              <path d="M3 3l8 8M11 3l-8 8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
          </button>
        </header>
        <div className={styles.sheet__body}>{children}</div>
      </aside>
    </div>
  )
}
