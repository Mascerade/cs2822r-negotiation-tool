import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { Insight } from '../../api/caseTypes'
import { INSIGHT_KINDS } from '../../lib/caseHelpers'
import { useCaseContext } from '../../state/CaseContext'
import { ConfidenceBadge } from '../ConfidenceBadge/ConfidenceBadge'
import { Disclosure } from '../Disclosure/Disclosure'
import { SimGrid } from '../SimGrid/SimGrid'
import { SourceChip } from '../SourceChip/SourceChip'
import styles from './ExploreResults.module.scss'

function InsightCard({ insight }: { insight: Insight }) {
  return (
    <li className={styles['explore-results__insight']}>
      <div className={styles['explore-results__insight-head']}>
        <p className={styles['explore-results__statement']}>{insight.statement}</p>
        <ConfidenceBadge confidence={insight.confidence} />
      </div>
      {insight.detail && <p className={styles['explore-results__detail']}>{insight.detail}</p>}
      {(insight.citations.length > 0 || insight.supporting.length > 0) && (
        <div className={styles['explore-results__chips']}>
          {insight.citations.map((c, i) => (
            <SourceChip key={`c${i}`} source={c} />
          ))}
          {insight.supporting.slice(0, 3).map((id) => (
            <SourceChip
              key={id}
              source={{ type: 'sim', experiment_id: id, doc_id: null, quote: null, verified: true, round: null }}
            />
          ))}
        </div>
      )}
    </li>
  )
}

export function ExploreResults() {
  const { data, refresh } = useCaseContext()
  const synthesis = data.synthesis!
  const [retrying, setRetrying] = useState(false)
  const designed = data.experiments.filter((e) => data.strategies.find((s) => s.id === e.strategy_id)?.source === 'designer')
  const finished = designed.filter((e) => e.status === 'complete')
  const deals = finished.filter((e) => e.outcome?.end_reason === 'agreement').length
  const walkouts = finished.filter((e) => e.outcome?.end_reason === 'walk_away').length
  const learnFailed = data.quiz_status === 'error' || data.graph_status === 'error'

  return (
    <div className={styles['explore-results']}>
      <p className={styles['explore-results__eyebrow']}>What the simulations say</p>
      <h1 className={styles['explore-results__headline']}>{synthesis.headline}</h1>
      <p className={styles['explore-results__stats']}>
        {finished.length} simulations · {deals} {deals === 1 ? 'deal' : 'deals'} · {walkouts}{' '}
        {walkouts === 1 ? 'walkout' : 'walkouts'}
      </p>

      {INSIGHT_KINDS.map(({ kind, title, lede }) => {
        const items = synthesis.insights.filter((i) => i.kind === kind)
        if (!items.length) return null
        return (
          <section key={kind} className={styles['explore-results__group']}>
            <h2 className={styles['explore-results__group-title']}>{title}</h2>
            <p className={styles['explore-results__group-lede']}>{lede}</p>
            <ul className={styles['explore-results__insights']}>
              {items.map((i) => (
                <InsightCard key={i.id} insight={i} />
              ))}
            </ul>
          </section>
        )
      })}

      <div className={styles['explore-results__more']}>
        <Disclosure title="How each approach fared" meta={`${synthesis.strategies.length} strategies`}>
          <ul className={styles['explore-results__strategies']}>
            {synthesis.strategies.map((s) => {
              const strategy = data.strategies.find((x) => x.id === s.strategy_id)
              return (
                <li key={s.strategy_id}>
                  <span className={styles['explore-results__strategy-name']}>{strategy?.name}</span>
                  <span className={styles['explore-results__strategy-score']}>
                    {s.deals} of {s.total} deals
                  </span>
                  <span className={styles['explore-results__strategy-take']}>{s.takeaway || strategy?.summary}</span>
                </li>
              )
            })}
          </ul>
        </Disclosure>
        <Disclosure title="Who they might be" meta={`${data.profiles.length} guesses`}>
          <ul className={styles['explore-results__strategies']}>
            {data.profiles.map((p) => (
              <li key={p.id}>
                <span className={styles['explore-results__strategy-name']}>{p.label}</span>
                <span className={styles['explore-results__strategy-score']}>{p.plausibility} plausibility</span>
                <span className={styles['explore-results__strategy-take']}>{p.summary}</span>
              </li>
            ))}
          </ul>
        </Disclosure>
        <Disclosure title="All simulations" meta={`${designed.length}`}>
          <SimGrid experiments={designed} />
        </Disclosure>
      </div>

      <footer className={styles['explore-results__footer']}>
        {learnFailed ? (
          <button
            type="button"
            className={styles['explore-results__next']}
            disabled={retrying}
            onClick={async () => {
              setRetrying(true)
              await api.prepare(data.id).catch(() => undefined)
              refresh()
              setRetrying(false)
            }}
          >
            Prepare the quiz and map again
          </button>
        ) : (
          <Link className={styles['explore-results__next']} to={`/cases/${data.id}/learn`}>
            Take the quiz
          </Link>
        )}
      </footer>
    </div>
  )
}
