import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import type { Insight } from '../../api/caseTypes'
import { INSIGHT_KIND, outcomeTone } from '../../lib/caseHelpers'
import { cx } from '../../lib/cx'
import { useCaseContext } from '../../state/CaseContext'
import { ConfidenceMeter } from '../ConfidenceMeter/ConfidenceMeter'
import { SimGrid } from '../SimGrid/SimGrid'
import { SourceChip } from '../SourceChip/SourceChip'
import styles from './ExploreResults.module.scss'

const SHOWN = 5

function InsightRow({ insight }: { insight: Insight }) {
  const [open, setOpen] = useState(false)
  return (
    <li className={cx(styles.results__insight, open && styles['results__insight--open'])}>
      <div className={styles['results__insight-head']} onClick={() => setOpen((v) => !v)}>
        <span className={cx(styles.results__kind, styles[`results__kind--${insight.kind}`])}>{INSIGHT_KIND[insight.kind]}</span>
        <button type="button" className={styles.results__statement} aria-expanded={open}>
          {insight.statement}
        </button>
        <ConfidenceMeter confidence={insight.confidence} />
      </div>
      {open && (
        <div className={styles.results__detail}>
          {insight.detail && <p>{insight.detail}</p>}
          <div className={styles.results__chips}>
            {insight.citations.map((c, i) => (
              <SourceChip key={`c${i}`} source={c} />
            ))}
            {insight.supporting.slice(0, 3).map((id) => (
              <SourceChip key={id} source={{ type: 'sim', experiment_id: id, doc_id: null, quote: null, verified: true, round: null }} />
            ))}
          </div>
        </div>
      )}
    </li>
  )
}

export function ExploreResults() {
  const { data, refresh } = useCaseContext()
  const navigate = useNavigate()
  const synthesis = data.synthesis!
  const [showAll, setShowAll] = useState(false)
  const [showSims, setShowSims] = useState(false)
  const [busy, setBusy] = useState(false)
  const designed = data.experiments.filter((e) => data.strategies.find((s) => s.id === e.strategy_id)?.source === 'designer')
  const finished = designed.filter((e) => e.status === 'complete')
  const count = (tone: string) => finished.filter((e) => outcomeTone(e) === tone).length
  const failed = designed.filter((e) => e.status === 'error').length
  const insights = showAll ? synthesis.insights : synthesis.insights.slice(0, SHOWN)
  const revisiting = data.stage !== 'explore'

  const next = async () => {
    setBusy(true)
    try {
      if (data.quiz_status === 'error' || data.graph_status === 'error') {
        await api.prepare(data.id)
        refresh()
      } else {
        await api.advance(data.id)
        // Wait for the new stage locally, or the route guard sends us straight back.
        await refresh()
        navigate(`/cases/${data.id}/learn`)
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={styles.results}>
      <h1 className={styles.results__headline}>{synthesis.headline}</h1>

      <button type="button" className={styles.results__outcomes} onClick={() => setShowSims((v) => !v)} aria-expanded={showSims}>
        <span className={styles.results__squares} aria-hidden="true">
          {designed.map((e) => (
            <span key={e.id} className={cx(styles.results__square, styles[`results__square--${outcomeTone(e)}`])} />
          ))}
        </span>
        <span className={styles.results__tally}>
          {count('deal')} deals · {count('walk')} walkouts · {count('none')} no deal
        </span>
      </button>
      {failed > 0 && !revisiting && (
        <button
          type="button"
          className={styles.results__retry}
          disabled={busy}
          onClick={async () => {
            setBusy(true)
            await api.retryFailed(data.id).catch(() => undefined)
            await refresh()
            setBusy(false)
          }}
        >
          Retry {failed} failed
        </button>
      )}
      {showSims && (
        <div className={styles.results__sims}>
          <SimGrid experiments={designed} />
        </div>
      )}

      <ul className={styles.results__insights}>
        {insights.map((i) => (
          <InsightRow key={i.id} insight={i} />
        ))}
      </ul>
      {synthesis.insights.length > SHOWN && (
        <button type="button" className={styles.results__more} onClick={() => setShowAll((v) => !v)}>
          {showAll ? 'Show fewer' : `Show ${synthesis.insights.length - SHOWN} more`}
        </button>
      )}

      <h2 className={styles.results__section}>Strategies</h2>
      <ul className={styles.results__strategies}>
        {synthesis.strategies.map((s) => {
          const strategy = data.strategies.find((x) => x.id === s.strategy_id)
          return (
            <li key={s.strategy_id} title={s.takeaway || strategy?.summary}>
              <span className={styles['results__strategy-name']}>{strategy?.name}</span>
              <span className={styles['results__strategy-bar']} aria-hidden="true">
                <span style={{ width: `${s.total ? (s.deals / s.total) * 100 : 0}%` }} />
              </span>
              <span className={styles['results__strategy-score']}>
                {s.deals}/{s.total}
              </span>
            </li>
          )
        })}
      </ul>

      {!revisiting && (
        <footer className={styles.results__footer}>
          <button type="button" className={styles.results__next} disabled={busy || data.quiz_status === 'working' || data.quiz_status === 'pending'} onClick={next}>
            {data.quiz_status === 'error' || data.graph_status === 'error'
              ? 'Retry preparing the quiz'
              : data.quiz_status === 'ready'
                ? 'Continue to quiz'
                : 'Preparing quiz…'}
          </button>
        </footer>
      )}
    </div>
  )
}
