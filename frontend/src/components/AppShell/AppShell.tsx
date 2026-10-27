import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import styles from './AppShell.module.scss'

interface Props {
  /** Centered content in the top bar (e.g. the step switcher). */
  center?: ReactNode
  /** Right-aligned content in the top bar. */
  right?: ReactNode
  children: ReactNode
}

export function AppShell({ center, right, children }: Props) {
  return (
    <div className={styles['app-shell']}>
      <header className={styles['app-shell__bar']}>
        <Link to="/" className={styles['app-shell__brand']}>
          <svg viewBox="0 0 32 32" className={styles['app-shell__mark']} aria-hidden="true">
            <path d="M7 9a7 7 0 0 1 0 14z" fill="#2f6fb5" />
            <path d="M25 9a7 7 0 0 0 0 14z" fill="#b7791f" />
            <rect x="15" y="7" width="2" height="18" rx="1" fill="currentColor" />
          </svg>
          <span className={styles['app-shell__name']}>NegotiAItor</span>
        </Link>
        <div className={styles['app-shell__center']}>{center}</div>
        <div className={styles['app-shell__right']}>
          {import.meta.env.VITE_MOCK === '1' && <span className={styles['app-shell__demo']}>Demo</span>}
          {right}
        </div>
      </header>
      <main className={styles['app-shell__main']}>{children}</main>
    </div>
  )
}
