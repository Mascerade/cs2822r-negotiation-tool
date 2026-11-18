import { Fragment, useState } from 'react'
import { Link } from 'react-router-dom'
import type { Experiment } from '../../api/caseTypes'
import { outcomeLabel, outcomeTone } from '../../lib/caseHelpers'
import { cx } from '../../lib/cx'
import { coverage, evidenceFor } from '../../lib/evidence'
import { useCaseContext } from '../../state/CaseContext'
import { EvidenceCard } from '../EvidenceCard/EvidenceCard'
import styles from './StrategyMatrix.module.scss'

/** Every test from exploring: strategies down, guessed counterparts across, one dot per run. */
export function StrategyMatrix({ experiments }: { experiments: Experiment[] }) {
  const { data } = useCaseContext()
  const strategies = data.strategies.filter((s) => experiments.some((e) => e.strategy_id === s.id))
  const score = (id: string) => {
    const done = experiments.filter((e) => e.strategy_id === id && e.status === 'complete')
    return { deals: done.filter((e) => outcomeTone(e) === 'deal').length, total: done.length }
  }
  // Open the strongest strategy by default, so the card is visible without a click.
  const best = [...strategies].sort((a, b) => score(b.id).deals - score(a.id).deals)[0]?.id ?? null
  const [open, setOpen] = useState<string | null>(best)
  const cov = coverage(data, experiments)

  return (
    <div className={styles.matrix}>
      <p className={styles.matrix__summary}>
        {cov.runs} runs: {cov.strategies} strategies against {cov.profiles} guessed counterparts. {cov.covered} of {cov.possible} pairings tested.
      </p>
      <div className={styles.matrix__scroll}>
        <table className={styles.matrix__table}>
          <thead>
            <tr>
              <th />
              {data.profiles.map((p) => (
                <th key={p.id} scope="col" title={p.summary}>
                  {p.label}
                </th>
              ))}
              <th scope="col">Deals</th>
            </tr>
          </thead>
          <tbody>
            {strategies.map((s) => {
              const runs = experiments.filter((e) => e.strategy_id === s.id)
              const { deals, total } = score(s.id)
              const isOpen = open === s.id
              return (
                <Fragment key={s.id}>
                  <tr className={cx(styles.matrix__row, isOpen && styles['matrix__row--open'])} onClick={() => setOpen(isOpen ? null : s.id)}>
                    <th scope="row" title={s.summary}>
                      <button type="button" aria-expanded={isOpen}>
                        {s.name}
                      </button>
                    </th>
                    {data.profiles.map((p) => {
                      const cell = runs.filter((e) => e.profile_id === p.id)
                      return (
                        <td key={p.id}>
                          {cell.length === 0 ? (
                            <span className={styles.matrix__untested} title="Not tested" />
                          ) : (
                            cell.map((e) => (
                              <Link
                                key={e.id}
                                to={`/cases/${data.id}/sims/${e.run_id}`}
                                className={cx(styles.matrix__dot, styles[`matrix__dot--${outcomeTone(e)}`])}
                                title={`${outcomeLabel(e.outcome)}${e.outcome ? `, round ${e.outcome.rounds}` : ''}`}
                                onClick={(ev) => ev.stopPropagation()}
                              />
                            ))
                          )}
                        </td>
                      )
                    })}
                    <td className={styles.matrix__score}>
                      {deals}/{total}
                    </td>
                  </tr>
                  {isOpen && (
                    <tr className={styles.matrix__detail}>
                      <td colSpan={data.profiles.length + 2}>
                        <p className={styles.matrix__about}>{s.summary}</p>
                        <EvidenceCard
                          evidence={evidenceFor(
                            data,
                            runs.map((e) => e.id),
                          )}
                        />
                      </td>
                    </tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className={styles.matrix__legend}>
        <span className={cx(styles.matrix__dot, styles['matrix__dot--deal'])} /> Deal
        <span className={cx(styles.matrix__dot, styles['matrix__dot--none'])} /> No deal
        <span className={cx(styles.matrix__dot, styles['matrix__dot--walk'])} /> Walked out
        <span className={styles.matrix__untested} /> Not tested
      </p>
    </div>
  )
}
