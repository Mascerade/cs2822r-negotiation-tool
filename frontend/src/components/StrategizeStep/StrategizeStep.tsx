import { useState } from 'react'
import { api } from '../../api/client'
import type { StrategyTest } from '../../api/caseTypes'
import { cx } from '../../lib/cx'
import { useTween } from '../../lib/useTween'
import { useCaseContext } from '../../state/CaseContext'
import { ConfidenceBadge } from '../ConfidenceBadge/ConfidenceBadge'
import { DealStrip } from '../DealStrip/DealStrip'
import { NegotiationMap } from '../NegotiationMap/NegotiationMap'
import { PhaseLoader } from '../PhaseLoader/PhaseLoader'
import { SourceChip } from '../SourceChip/SourceChip'
import styles from './StrategizeStep.module.scss'

const RUNNING = ['matching', 'simulating', 'predicting']

function Legend() {
  return (
    <div className={styles['strategize__legend']}>
      <span>
        <i className={cx(styles['strategize__swatch'], styles['strategize__swatch--you'])} /> Leans to you
      </span>
      <span>
        <i className={styles['strategize__swatch']} /> Neutral
      </span>
      <span>
        <i className={cx(styles['strategize__swatch'], styles['strategize__swatch--them'])} /> Leans to them
      </span>
      <span>Size is power</span>
      <span>
        <i className={styles['strategize__dash']} /> Dashed means inferred
      </span>
    </div>
  )
}

function TestProgress({ test }: { test: StrategyTest }) {
  const { data, refresh } = useCaseContext()
  const exps = data.experiments.filter((e) => test.experiment_ids.includes(e.id))
  const done = exps.filter((e) => ['complete', 'error', 'stopped'].includes(e.status)).length
  const text = {
    matching: 'Checking whether the simulations already tried this…',
    simulating: `Simulating your strategy · ${done} of ${exps.length} done`,
    predicting: 'Predicting how the map changes…',
  }[test.status as 'matching' | 'simulating' | 'predicting']
  return (
    <div className={styles['strategize__progress']}>
      <span className={styles['strategize__spinner']} aria-hidden="true" />
      <span className={styles['strategize__progress-text']}>{text}</span>
      {test.status !== 'matching' && (
        <button
          type="button"
          className={styles['strategize__quiet']}
          onClick={() => api.stopStrategy(data.id, test.id).then(refresh).catch(() => undefined)}
        >
          {test.prediction ? 'Stop here' : 'Stop'}
        </button>
      )}
    </div>
  )
}

function Panel({ test }: { test: StrategyTest | undefined }) {
  if (!test) {
    return (
      <div className={styles['strategize__intro']}>
        <h2 className={styles['strategize__panel-title']}>Try a strategy</h2>
        <p className={styles['strategize__muted']}>
          Describe a move you're considering. If the simulations already tried it, you'll see the answer right away.
          If not, new simulations run and the map shows what changes.
        </p>
      </div>
    )
  }
  const p = test.prediction
  return (
    <div className={styles['strategize__panel-body']}>
      <p className={styles['strategize__eyebrow']}>Your strategy</p>
      <h2 className={styles['strategize__panel-title']}>{test.strategy?.name ?? test.text}</h2>
      {test.strategy && <p className={styles['strategize__muted']}>{test.text}</p>}
      {RUNNING.includes(test.status) && <TestProgress test={test} />}
      {test.reused_experiment_ids.length > 0 && (
        <p className={styles['strategize__note']}>
          Already covered by {test.reused_experiment_ids.length} earlier{' '}
          {test.reused_experiment_ids.length === 1 ? 'simulation' : 'simulations'}. {test.match_rationale}
        </p>
      )}
      {test.status === 'error' && <p className={styles['strategize__error']}>{test.error}</p>}
      {test.status === 'stopped' && !p && <p className={styles['strategize__muted']}>Stopped before any result.</p>}

      {p && (
        <>
          <div className={styles['strategize__summary']}>
            <p>{p.summary}</p>
            <ConfidenceBadge confidence={p.confidence} />
          </div>

          {p.changes.length > 0 && (
            <section className={styles['strategize__section']}>
              <h3 className={styles['strategize__section-title']}>What changes</h3>
              <ul className={styles['strategize__changes']}>
                {p.changes.map((c) => (
                  <li key={c.node_id}>
                    <span className={styles['strategize__badge']}>{c.badge}</span>
                    <span className={styles['strategize__muted']}>{c.reason}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {p.counter_arguments.length > 0 && (
            <section className={styles['strategize__section']}>
              <h3 className={styles['strategize__section-title']}>Expect them to say</h3>
              <ul className={styles['strategize__quotes']}>
                {p.counter_arguments.map((c, i) => (
                  <li key={i}>
                    <q>{c.text}</q>
                    {c.experiment_id && (
                      <SourceChip
                        source={{ type: 'sim', experiment_id: c.experiment_id, round: c.round, doc_id: null, quote: null, verified: true }}
                      />
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className={styles['strategize__section']}>
            <h3 className={styles['strategize__section-title']}>Likely outcome</h3>
            <p className={styles['strategize__outcome']}>
              <strong>
                {p.deals} of {p.total}
              </strong>{' '}
              reached a deal. {p.typical_terms}
            </p>
          </section>
        </>
      )}
    </div>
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
      <div className={styles['strategize__center']}>
        <p className={styles['strategize__muted']}>The map couldn't be drawn.</p>
        <button type="button" className={styles['strategize__primary']} onClick={() => api.prepare(data.id).then(refresh).catch(() => undefined)}>
          Try again
        </button>
      </div>
    )
  }
  if (!data.graph) return <PhaseLoader title="Drawing the map" detail="Who has power, who leans which way, and where a deal could land." />

  const graph = data.graph
  const predicted = prediction ? graph.deal.predicted + (prediction.after.deal.predicted - graph.deal.predicted) * t : graph.deal.predicted
  const predictedLabel = prediction && t > 0.5 ? prediction.after.deal.predicted_label : graph.deal.predicted_label
  const suggestions = (data.synthesis?.insights ?? [])
    .filter((i) => i.kind === 'works' || i.kind === 'leverage')
    .slice(0, 3)
    .map((i) => i.statement.replace(/^\(Demo\)\s*/, ''))

  const submit = async () => {
    if (!text.trim() || running) return
    setSubmitting(true)
    setError(null)
    try {
      const created = await api.testStrategy(data.id, text.trim())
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
    <div className={styles['strategize']}>
      <div className={styles['strategize__main']}>
        <div className={styles['strategize__map-card']}>
          <div className={styles['strategize__map-head']}>
            <h1 className={styles['strategize__title']}>The negotiation, mapped</h1>
            {prediction && (
              <div className={styles['strategize__toggle']} role="group" aria-label="Compare">
                {(['before', 'after'] as const).map((v) => (
                  <button
                    key={v}
                    type="button"
                    aria-pressed={view === v}
                    className={cx(styles['strategize__toggle-item'], view === v && styles['strategize__toggle-item--on'])}
                    onClick={() => setView(v)}
                  >
                    {v === 'before' ? 'Now' : 'With your strategy'}
                  </button>
                ))}
              </div>
            )}
          </div>
          <NegotiationMap before={graph} after={prediction?.after} changes={prediction?.changes} t={t} />
          <DealStrip deal={graph.deal} predicted={predicted} predictedLabel={predictedLabel} />
          <Legend />
        </div>

        <form
          className={styles['strategize__composer']}
          onSubmit={(e) => {
            e.preventDefault()
            submit()
          }}
        >
          <textarea
            className={styles['strategize__input']}
            rows={2}
            value={text}
            placeholder="What would you try? For example: offer to register people where they are, with weekly check-ins."
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) submit()
            }}
          />
          <button type="submit" className={styles['strategize__primary']} disabled={!text.trim() || running || submitting}>
            Test it
          </button>
        </form>
        {error && <p className={styles['strategize__error']}>{error}</p>}
        {suggestions.length > 0 && !text && (
          <div className={styles['strategize__suggestions']}>
            {suggestions.map((s) => (
              <button key={s} type="button" className={styles['strategize__suggestion']} onClick={() => setText(s)}>
                {s}
              </button>
            ))}
          </div>
        )}
      </div>

      <aside className={styles['strategize__panel']}>
        {tests.length > 1 && (
          <div className={styles['strategize__history']}>
            {tests.map((x) => (
              <button
                key={x.id}
                type="button"
                className={cx(styles['strategize__chip'], x.id === test?.id && styles['strategize__chip--on'])}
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
        <Panel test={test} />
      </aside>
    </div>
  )
}
