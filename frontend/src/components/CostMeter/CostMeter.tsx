import { useEffect, useRef, useState } from 'react'
import type { CostAgent, CostEntry, CostSummary, RoleKey } from '../../api/types'
import { agentName, phaseLabel } from '../../lib/costLabels'
import { cx } from '../../lib/cx'
import { formatTokens, formatUsd } from '../../lib/format'
import styles from './CostMeter.module.scss'

interface Props {
  summary: CostSummary
  entries: CostEntry[]
  names: Record<RoleKey, string>
}

export function CostMeter({ summary, entries, names }: Props) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const agents: CostAgent[] = ['a', 'b', 'observer']
  const max = Math.max(...agents.map((a) => summary.by_agent[a]), 1e-9)

  return (
    <div className={styles['cost-meter']} ref={ref}>
      <button
        type="button"
        className={styles['cost-meter__button']}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <span className={styles['cost-meter__label']}>Spent</span>
        <span className={styles['cost-meter__total']}>{formatUsd(summary.total_usd)}</span>
      </button>

      {open && (
        <div className={styles['cost-meter__panel']} role="dialog" aria-label="Cost details">
          <ul className={styles['cost-meter__agents']}>
            {agents.map((agent) => (
              <li key={agent} className={styles['cost-meter__agent']}>
                <span className={styles['cost-meter__agent-name']}>{agentName(agent, names)}</span>
                <span className={styles['cost-meter__bar-track']}>
                  <span
                    className={cx(styles['cost-meter__bar'], styles[`cost-meter__bar--${agent}`])}
                    style={{ width: `${(summary.by_agent[agent] / max) * 100}%` }}
                  />
                </span>
                <span className={styles['cost-meter__agent-usd']}>{formatUsd(summary.by_agent[agent])}</span>
              </li>
            ))}
          </ul>
          {summary.cache_savings_usd > 0 && (
            <p className={styles['cost-meter__savings']}>
              Prompt caching has saved {formatUsd(summary.cache_savings_usd)} so far.
            </p>
          )}
          <div className={styles['cost-meter__table-wrap']}>
            <table className={styles['cost-meter__table']}>
              <thead>
                <tr>
                  <th scope="col">Call</th>
                  <th scope="col">Who</th>
                  <th scope="col" className={styles['cost-meter__num']}>
                    Tokens in
                  </th>
                  <th scope="col" className={styles['cost-meter__num']}>
                    Out
                  </th>
                  <th scope="col" className={styles['cost-meter__num']}>
                    Cost
                  </th>
                </tr>
              </thead>
              <tbody>
                {entries.length === 0 && (
                  <tr>
                    <td colSpan={5} className={styles['cost-meter__empty']}>
                      No API calls yet.
                    </td>
                  </tr>
                )}
                {entries.map((e, i) => (
                  <tr key={i}>
                    <td>{phaseLabel(e)}</td>
                    <td>{agentName(e.agent, names)}</td>
                    <td className={styles['cost-meter__num']} title={`${e.cache_read_tokens} read from cache`}>
                      {formatTokens(e.input_tokens + e.cache_write_tokens + e.cache_read_tokens)}
                    </td>
                    <td className={styles['cost-meter__num']}>{formatTokens(e.output_tokens)}</td>
                    <td className={styles['cost-meter__num']}>{formatUsd(e.usd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
