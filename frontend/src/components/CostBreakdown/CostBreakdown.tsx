import type { CostEntry, CostSummary, RoleKey } from '../../api/types'
import { agentName } from '../../lib/costLabels'
import { formatTokens, formatUsd } from '../../lib/format'
import styles from './CostBreakdown.module.scss'

interface Props {
  summary: CostSummary
  entries: CostEntry[]
  names: Record<RoleKey, string>
}

function sumTokens(entries: CostEntry[]) {
  return entries.reduce(
    (acc, e) => ({
      input: acc.input + e.input_tokens + e.cache_write_tokens + e.cache_read_tokens,
      cached: acc.cached + e.cache_read_tokens,
      output: acc.output + e.output_tokens,
    }),
    { input: 0, cached: 0, output: 0 },
  )
}

export function CostBreakdown({ summary, entries, names }: Props) {
  const wrapUp = entries.filter((e) => e.phase !== 'turn')
  const tokens = sumTokens(entries)
  return (
    <section className={styles['cost-breakdown']} aria-labelledby="cost-title">
      <div className={styles['cost-breakdown__head']}>
        <h3 id="cost-title" className={styles['cost-breakdown__title']}>
          What this run cost
        </h3>
        <p className={styles['cost-breakdown__total']}>{formatUsd(summary.total_usd)}</p>
      </div>

      <dl className={styles['cost-breakdown__agents']}>
        {(['a', 'b', 'observer'] as const).map((agent) => (
          <div key={agent} className={styles[`cost-breakdown__agent--${agent}`]}>
            <dt>{agentName(agent, names)}</dt>
            <dd>{formatUsd(summary.by_agent[agent])}</dd>
          </div>
        ))}
      </dl>

      <table className={styles['cost-breakdown__table']}>
        <caption className={styles['cost-breakdown__caption']}>Per round</caption>
        <thead>
          <tr>
            <th scope="col">Round</th>
            <th scope="col">{names.a}</th>
            <th scope="col">{names.b}</th>
            <th scope="col">Round total</th>
            <th scope="col">Running total</th>
          </tr>
        </thead>
        <tbody>
          {summary.by_round.map((r) => (
            <tr key={r.round}>
              <th scope="row">{r.round}</th>
              <td>{formatUsd(r.a_usd)}</td>
              <td>{formatUsd(r.b_usd)}</td>
              <td>{formatUsd(r.total_usd)}</td>
              <td>{formatUsd(r.cumulative_usd)}</td>
            </tr>
          ))}
          {wrapUp.map((e, i) => (
            <tr key={`w-${i}`} className={styles['cost-breakdown__wrap-row']}>
              <th scope="row">{e.phase === 'debrief' ? 'Debrief' : 'Analysis'}</th>
              <td colSpan={3}>
                {agentName(e.agent, names)} ({e.model})
              </td>
              <td>{formatUsd(e.usd)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <p className={styles['cost-breakdown__note']}>
        {formatTokens(tokens.input)} tokens read ({formatTokens(tokens.cached)} from the prompt cache) and{' '}
        {formatTokens(tokens.output)} written.
        {summary.cache_savings_usd > 0 && ` Caching saved about ${formatUsd(summary.cache_savings_usd)}.`}
      </p>
    </section>
  )
}
