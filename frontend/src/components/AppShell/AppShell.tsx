import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { RunListItem } from '../../api/types'
import { cx } from '../../lib/cx'
import { HistorySidebar } from '../HistorySidebar/HistorySidebar'
import styles from './AppShell.module.scss'

interface Props {
  runs: RunListItem[]
  historyError: string | null
  onDelete: (id: string) => Promise<void>
  children: ReactNode
}

export function AppShell({ runs, historyError, onDelete, children }: Props) {
  const [open, setOpen] = useState(false)
  return (
    <div className={styles['app-shell']}>
      <aside className={cx(styles['app-shell__sidebar'], open && styles['app-shell__sidebar--open'])}>
        <div className={styles['app-shell__brand-row']}>
          <Link to="/" className={styles['app-shell__brand']} onClick={() => setOpen(false)}>
            <svg viewBox="0 0 32 32" className={styles['app-shell__mark']} aria-hidden="true">
              <path d="M7 9a7 7 0 0 1 0 14z" fill="#2F6690" />
              <path d="M25 9a7 7 0 0 0 0 14z" fill="#B07D2B" />
              <rect x="15" y="7" width="2" height="18" rx="1" fill="currentColor" />
            </svg>
            NegotiAItor
          </Link>
          <button
            type="button"
            className={styles['app-shell__toggle']}
            aria-expanded={open}
            onClick={() => setOpen((v) => !v)}
          >
            {open ? 'Close' : 'History'}
          </button>
        </div>
        <div className={styles['app-shell__history']}>
          <HistorySidebar runs={runs} error={historyError} onDelete={onDelete} onNavigate={() => setOpen(false)} />
        </div>
      </aside>
      <main className={styles['app-shell__main']}>{children}</main>
    </div>
  )
}
