import { useEffect, useMemo, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { api } from '../../api/client'
import type { Insight } from '../../api/caseTypes'
import type { LiveLine, LiveSession as Session } from '../../api/liveTypes'
import { INSIGHT_KIND } from '../../lib/caseHelpers'
import { cx } from '../../lib/cx'
import { NOTE_SECTIONS, clock, replayLive, type LiveState } from '../../lib/live'
import { useTween } from '../../lib/useTween'
import { useCaseContext } from '../../state/CaseContext'
import { DealStrip } from '../DealStrip/DealStrip'
import { LiveDebrief } from '../LiveDebrief/LiveDebrief'
import { NegotiationMap } from '../NegotiationMap/NegotiationMap'
import { PersonaBars } from '../PersonaBars/PersonaBars'
import { PhaseLoader } from '../PhaseLoader/PhaseLoader'
import styles from './LiveSession.module.scss'

// Words appear as they're transcribed; each finished line is labeled, then the panel updates.
const WORD_MS = 55
const LABEL_MS = 650

type Tab = 'notes' | 'lessons' | 'map'

export function LiveSession() {
  const { data } = useCaseContext()
  const location = useLocation()
  const speed = Number(new URLSearchParams(location.search).get('speed')) || 1
  const [session, setSession] = useState<Session | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [count, setCount] = useState(0)
  const [words, setWords] = useState(0)
  const [paused, setPaused] = useState(false)
  const [ended, setEnded] = useState(false)
  const [tab, setTab] = useState<Tab>('notes')

  useEffect(() => {
    api
      .liveSession(data.id)
      .then(setSession)
      .catch((e: Error) => setError(e.message))
  }, [data.id])

  // Playback: type the current line word by word, then hand it to the labeler.
  useEffect(() => {
    if (!session || paused || ended || count >= session.lines.length) return
    const total = session.lines[count].text.split(/\s+/).length
    const id = window.setTimeout(
      () => {
        if (words < total) setWords((w) => w + 1)
        else {
          setCount((c) => c + 1)
          setWords(0)
        }
      },
      (words < total ? WORD_MS : LABEL_MS) / speed,
    )
    return () => window.clearTimeout(id)
  }, [session, paused, ended, count, words, speed])

  const live = useMemo(() => (session ? replayLive(data, session, count) : null), [data, session, count])
  const previous = useMemo(() => (session && count > 0 ? replayLive(data, session, count - 1) : null), [data, session, count])

  if (error) {
    return (
      <PhaseLoader title="Live sessions aren't set up here" still>
        <p className={styles.live__error}>{error}</p>
      </PhaseLoader>
    )
  }
  if (!session || !live) return <PhaseLoader title="Connecting" />
  if (ended) return <LiveDebrief session={session} live={live} heard={count} onResume={() => setEnded(false)} />

  const current = session.lines[count]
  const at = current?.at ?? session.lines[session.lines.length - 1]?.at ?? 0

  return (
    <div className={styles.live}>
      <header className={styles.live__bar}>
        <span className={cx(styles.live__rec, paused && styles['live__rec--paused'])}>
          <span className={styles['live__rec-dot']} aria-hidden="true" />
          {paused ? 'Paused' : 'Listening'}
          <span className={styles.live__clock}>{clock(at)}</span>
        </span>
        <h1 className={styles.live__title}>{session.title}</h1>
        <div className={styles.live__controls}>
          <button type="button" className={styles.live__quiet} onClick={() => setPaused((p) => !p)}>
            {paused ? 'Resume' : 'Pause'}
          </button>
          <button type="button" className={styles.live__end} onClick={() => setEnded(true)}>
            End session
          </button>
        </div>
      </header>

      {/* The map needs room: its tab widens the panel. */}
      <div className={cx(styles.live__body, tab === 'map' && styles['live__body--wide'])}>
        <Transcript lines={session.lines.slice(0, count)} current={current} words={words} insights={data.synthesis?.insights ?? []} />

        <aside className={styles.live__panel}>
          {live.unexpected && (
            <div className={styles.live__alert} role="status">
              <strong>{live.unexpected.text}</strong>
              <span>Added a new persona from what they've said. Lessons written for C. may not apply.</span>
            </div>
          )}

          <section className={styles.live__section}>
            <h2 className={styles.live__heading}>Who you're facing</h2>
            {count === 0 ? (
              <p className={styles.live__empty}>Waiting for them to speak.</p>
            ) : (
              <PersonaBars personas={live.personas} leader={live.leader} />
            )}
          </section>

          <div className={styles.live__tabs} role="tablist">
            {(['notes', 'lessons', 'map'] as const).map((t) => (
              <button
                key={t}
                type="button"
                role="tab"
                aria-selected={tab === t}
                className={cx(styles.live__tab, tab === t && styles['live__tab--on'])}
                onClick={() => setTab(t)}
              >
                {t === 'notes' ? 'Notes' : t === 'lessons' ? `Lessons ${Object.keys(live.lessons).length}/${data.synthesis?.insights.length ?? 0}` : 'Map'}
              </button>
            ))}
          </div>

          {tab === 'notes' && <Notes live={live} />}
          {tab === 'lessons' && <Lessons live={live} insights={data.synthesis?.insights ?? []} />}
          {tab === 'map' && <LiveMap live={live} previous={previous} count={count} />}
        </aside>
      </div>
    </div>
  )
}

function Transcript({ lines, current, words, insights }: { lines: LiveLine[]; current?: LiveLine; words: number; insights: Insight[] }) {
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => {
    end.current?.scrollIntoView({ block: 'end', behavior: 'smooth' })
  }, [lines.length, words])
  const typing = current && words > 0 ? current.text.split(/\s+/).slice(0, words).join(' ') : null
  return (
    <section className={styles.live__transcript} aria-live="polite">
      {lines.map((line) => (
        <Utterance key={line.id} line={line} text={line.text} insights={insights} />
      ))}
      {current && typing && <Utterance line={current} text={typing} typing insights={insights} />}
      <div ref={end} />
    </section>
  )
}

function Utterance({ line, text, typing = false, insights }: { line: LiveLine; text: string; typing?: boolean; insights: Insight[] }) {
  const tags = typing
    ? []
    : [
        ...(line.label.new_persona ? ['New counterpart'] : []),
        ...(line.label.surprise && !line.label.new_persona ? ['Not predicted'] : []),
        ...(line.label.lessons ?? []).map((id) => {
          const insight = insights.find((i) => i.id === id)
          return insight ? `${INSIGHT_KIND[insight.kind]}: ${insight.statement}` : ''
        }),
      ].filter(Boolean)
  return (
    <div className={cx(styles.live__line, styles[`live__line--${line.speaker}`])}>
      <span className={styles.live__who}>
        {line.speaker === 'them' ? 'Them' : 'You'}
        <span>{clock(line.at)}</span>
      </span>
      <p className={styles.live__said}>
        {text}
        {typing && <span className={styles.live__caret} aria-hidden="true" />}
      </p>
      {tags.length > 0 && (
        <div className={styles.live__tags}>
          {tags.map((t) => (
            <span key={t} className={cx(styles.live__tag, (t === 'New counterpart' || t === 'Not predicted') && styles['live__tag--alert'])}>
              {t}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

function Notes({ live }: { live: LiveState }) {
  const filled = NOTE_SECTIONS.filter((s) => live.notes[s.key].length)
  if (!filled.length) return <p className={styles.live__empty}>Notes appear as the conversation goes.</p>
  return (
    <div className={styles.live__notes}>
      {filled.map((s) => (
        <section key={s.key}>
          <h3>{s.title}</h3>
          <ul>
            {live.notes[s.key].map((n) => (
              <li key={n.text}>{n.text}</li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}

function Lessons({ live, insights }: { live: LiveState; insights: Insight[] }) {
  const came = insights.filter((i) => live.lessons[i.id]).sort((a, b) => live.lessons[a.id].at - live.lessons[b.id].at)
  const waiting = insights.filter((i) => !live.lessons[i.id])
  return (
    <div className={styles.live__lessons}>
      {live.surprises.length > 0 && (
        <section>
          <h3>Didn't see coming</h3>
          <ul>
            {live.surprises.map((s) => (
              <li key={s.text} className={styles['live__lesson--surprise']}>
                <span>{clock(s.at)}</span>
                {s.text}
              </li>
            ))}
          </ul>
        </section>
      )}
      <section>
        <h3>Came up</h3>
        {came.length ? (
          <ul>
            {came.map((i) => (
              <li key={i.id} className={styles['live__lesson--came']}>
                <span>{clock(live.lessons[i.id].at)}</span>
                {i.statement}
              </li>
            ))}
          </ul>
        ) : (
          <p className={styles.live__empty}>None yet.</p>
        )}
      </section>
      {waiting.length > 0 && (
        <section>
          <h3>Not raised yet</h3>
          <ul>
            {waiting.map((i) => (
              <li key={i.id} className={styles['live__lesson--waiting']}>
                <span />
                {i.statement}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

function LiveMap({ live, previous, count }: { live: LiveState; previous: LiveState | null; count: number }) {
  const t = useTween(1, 700, count)
  if (!live.graph) return null
  const before = previous?.graph ?? live.graph
  const deal = live.graph.deal
  const from = previous?.deal?.predicted ?? deal.predicted
  const to = live.deal?.predicted ?? deal.predicted
  return (
    <div className={styles.live__map}>
      <NegotiationMap before={before} after={live.graph} changes={live.changes} t={t} />
      <DealStrip deal={deal} predicted={from + (to - from) * t} predictedLabel={live.deal?.label ?? deal.predicted_label} />
    </div>
  )
}
