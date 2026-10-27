import type { ReactNode } from 'react'
import styles from './PhaseLoader.module.scss'

interface Props {
  title: string
  detail?: ReactNode
  /** No spinner: for end states such as errors. */
  still?: boolean
  children?: ReactNode
}

export function PhaseLoader({ title, detail, still = false, children }: Props) {
  return (
    <div className={styles['phase-loader']} role="status" aria-live="polite">
      {!still && <span className={styles['phase-loader__spinner']} aria-hidden="true" />}
      <h2 className={styles['phase-loader__title']}>{title}</h2>
      {detail && <p className={styles['phase-loader__detail']}>{detail}</p>}
      {children}
    </div>
  )
}
