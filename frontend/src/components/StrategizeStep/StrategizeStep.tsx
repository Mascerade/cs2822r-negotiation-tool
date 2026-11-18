import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { StrategyTest } from '../../api/caseTypes'
import { cx } from '../../lib/cx'
import { evidenceFor } from '../../lib/evidence'
import { useTween } from '../../lib/useTween'
import { mockMove } from '../../mock/hint'
import { useCaseContext } from '../../state/CaseContext'
import { ConfidenceMeter } from '../ConfidenceMeter/ConfidenceMeter'
import { DealStrip } from '../DealStrip/DealStrip'
import { EvidenceCard } from '../EvidenceCard/EvidenceCard'
import { NegotiationMap } from '../NegotiationMap/NegotiationMap'
import { PhaseLoader } from '../PhaseLoader/PhaseLoader'
import { SourceChip } from '../SourceChip/SourceChip'
import styles from './StrategizeStep.module.scss'

const RUNNING = ['matching', 'simulating', 'predicting']

function Progress({ test }: { test: StrategyTest }) {
  const { data, refresh } = useCaseContext()
  const exps = data.experiments.filter((e) => test.experiment_ids.includes(e.id))
  const done = exps.filter((e) => ['complete', 'error', 'stopped'].includes(e.status)).length
  const text =
    test.status === 'matching' ? 'Checking past runs' : test.status === 'predicting' ? 'Predicting' : `Simulating ${done}/${exps.length}`
  return (
    <div className={styles.strategize__progress}>
      <span className={styles.strategize__spinner} aria-hidden="true" />
      <span>{text}</span>
      {test.status !== 'matching' && (
        <button type="button" onClick={() => api.stopStrategy(data.id, test.id).then(refresh).catch(() => undefined)}>
          Stop
        </button>
      )}
    </div>
  )
}

function Result({ test }: { test: StrategyTest }) {
  const { data } = useCaseContext()
  const [allQuotes, setAllQuotes] = useState(false)
  const p = test.prediction!
  const shift = data.graph!.deal.predicted - p.after.deal.predicted // positive = toward the user's ideal
  const verdict = shift > 0.05 ? 'better' : shift < -0.05 ? 'worse' : 'same'
  const quotes = allQuotes ? p.counter_arguments : p.counter_arguments.slice(0, 1)
  return (
    <>
      <div className={styles.strategize__verdict}>
        <span className={cx(styles['strategize__verdict-text'], styles[`strategize__verdict-text--${verdict}`])}>
          {verdict === 'better' ? 'Better for you' : verdict === 'worse' ? 'Worse for you' : 'About the same'}
        </span>
        <ConfidenceMeter confidence={p.confidence} />
      </div>
      <p className={styles.strategize__deals}>
        {p.deals}/{p.total} reached a deal{p.typical_terms ? ` · ${p.typical_terms}` : ''}
      </p>

      {p.changes.length > 0 && (
        <ul className={styles.strategize__changes}>
          {p.changes.map((c) => (
            <li key={c.node_id} title={c.reason}>
              {c.badge}
            </li>
          ))}
        </ul>
      )}

      {quotes.length > 0 && (
        <div className={styles.strategize__quotes}>
          <h3>They'll say</h3>
          {quotes.map((c, i) => (
            <figure key={i}>
              <blockquote>{c.text}</blockquote>
              {c.experiment_id && (
                <SourceChip source={{ type: 'sim', experiment_id: c.experiment_id, round: c.round, doc_id: null, quote: null, verified: true }} />
              )}
            </figure>
          ))}
          {p.counter_arguments.length > 1 && (
            <button type="button" onClick={() => setAllQuotes((v) => !v)}>
              {allQuotes ? 'Less' : `${p.counter_arguments.length - 1} more`}
            </button>
          )}
        </div>
      )}

      <div className={styles.strategize__evidence}>
        <h3>What this rests on</h3>
        <EvidenceCard
          evidence={evidenceFor(data, [...test.reused_experiment_ids, ...test.experiment_ids], { earlyRead: p.confidence.early_read })}
          runs
          compact
        />
      </div>
    </>
  )
}

export function StrategizeStep() {
  const { data, refresh } = useCaseContext()
  const tests = data.strategy_tests
  const [selected, setSelected] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [view, setView] = useState<'before' | 'after'>('after')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const test = tests.find((t) => t.id === selected) ?? tests[tests.length - 1]
  const prediction = test?.prediction ?? null
  const running = tests.some((t) => RUNNING.includes(t.status))
  // A new key for every new prediction (the early read and the final one differ in evidence).
  const morphKey = prediction ? `${test?.id}:${prediction.total}:${prediction.confidence.early_read}` : test?.id
  const t = useTween(view === 'after' && prediction ? 1 : 0, 750, morphKey)

  if (data.graph_status === 'error') {
    return (
      <PhaseLoader title="The map couldn't be drawn" still>
        <button type="button" className={styles.strategize__send} onClick={() => api.prepare(data.id).then(refresh).catch(() => undefined)}>
          Try again
        </button>
      </PhaseLoader>
    )
  }
  if (!data.graph) return <PhaseLoader title="Drawing the map" />

  const graph = data.graph
  const predicted = prediction ? graph.deal.predicted + (prediction.after.deal.predicted - graph.deal.predicted) * t : graph.deal.predicted
  const predictedLabel = prediction && t > 0.5 ? prediction.after.deal.predicted_label : graph.deal.predicted_label
  // In demo mode the recorded move comes first, so one click fills it in.
  const demoMove = mockMove()
  const suggestions = [
    ...(demoMove ? [demoMove] : []),
    ...(data.synthesis?.insights ?? []).filter((i) => i.kind === 'works' || i.kind === 'leverage').map((i) => i.statement),
  ].slice(0, 2)

  const submit = async (value = text) => {
    if (!value.trim() || running) return
    setSubmitting(true)
    setError(null)
    try {
      const created = await api.testStrategy(data.id, value.trim())
      setSelected(created.id)
      setView('after')
      setText('')
      refresh()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className={styles.strategize}>
      <div className={styles.strategize__main}>
        <div className={styles.strategize__head}>
          <h1 className={styles.strategize__title}>The map</h1>
          {api.liveAvailable && (
            <Link to={`/cases/${data.id}/live`} className={styles.strategize__live}>
              <span aria-hidden="true" />
              Go live
            </Link>
          )}
          {prediction && (
            <div className={styles.strategize__toggle} role="group" aria-label="Compare">
              {(['before', 'after'] as const).map((v) => (
                <button
                  key={v}
                  type="button"
                  aria-pressed={view === v}
                  className={cx(styles['strategize__toggle-item'], view === v && styles['strategize__toggle-item--on'])}
                  onClick={() => setView(v)}
                >
                  {v === 'before' ? 'Now' : 'With your move'}
                </button>
              ))}
            </div>
          )}
        </div>
        <NegotiationMap before={graph} after={prediction?.after} changes={prediction?.changes} t={t} />
        <DealStrip deal={graph.deal} predicted={predicted} predictedLabel={predictedLabel} />
        <p className={styles.strategize__legend}>
          <i className={cx(styles.strategize__dot, styles['strategize__dot--you'])} /> with you <i className={styles.strategize__dot} /> neutral{' '}
          <i className={cx(styles.strategize__dot, styles['strategize__dot--them'])} /> with them · size is power · dashed is inferred
        </p>

        <form
          className={styles.strategize__composer}
          onSubmit={(e) => {
            e.preventDefault()
            submit()
          }}
        >
          <input
            className={styles.strategize__input}
            value={text}
            placeholder="Try a move…"
            onChange={(e) => setText(e.target.value)}
            onFocus={() => {
              if (demoMove && !text && !running) setText(demoMove)
            }}
            aria-label="A strategy to test"
          />
          <button type="submit" className={styles.strategize__send} disabled={!text.trim() || running || submitting} aria-label="Test it">
            <svg viewBox="0 0 20 20" aria-hidden="true">
              <path d="M10 15V5M5.5 9.5 10 5l4.5 4.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        </form>
        {error && <p className={styles.strategize__error}>{error}</p>}
        {!text && !running && suggestions.length > 0 && (
          <div className={styles.strategize__suggestions}>
            {suggestions.map((s) => (
              <button key={s} type="button" onClick={() => setText(s)}>
                {s}
              </button>
            ))}
          </div>
        )}
      </div>

      <aside className={styles.strategize__panel}>
        {tests.length > 1 && (
          <div className={styles.strategize__history}>
            {tests.map((x) => (
              <button
                key={x.id}
                type="button"
                className={cx(x.id === test?.id && styles['strategize__history--on'])}
                onClick={() => {
                  setSelected(x.id)
                  setView('after')
                }}
                title={x.text}
              >
                {x.strategy?.name ?? x.text}
              </button>
            ))}
          </div>
        )}
        {!test ? (
          <p className={styles.strategize__empty}>Try a move to see how the map shifts.</p>
        ) : (
          <>
            <h2 className={styles['strategize__panel-title']}>{test.strategy?.name ?? test.text}</h2>
            {RUNNING.includes(test.status) && <Progress test={test} />}
            {test.reused_experiment_ids.length > 0 && (
              <p className={styles.strategize__note}>From {test.reused_experiment_ids.length} earlier runs</p>
            )}
            {test.status === 'error' && <p className={styles.strategize__error}>{test.error}</p>}
            {test.status === 'stopped' && !prediction && <p className={styles.strategize__empty}>Stopped.</p>}
            {prediction && <Result test={test} />}
          </>
        )}
      </aside>
    </div>
  )
}
