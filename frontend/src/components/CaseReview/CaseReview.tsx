import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { Estimate, ExploreSettings } from '../../api/caseTypes'
import { otherPrincipal } from '../../api/caseTypes'
import { FACT_STATUS, leaningText, parties } from '../../lib/caseHelpers'
import { cx } from '../../lib/cx'
import { formatUsd } from '../../lib/format'
import { useCaseContext } from '../../state/CaseContext'
import { IdeaInput } from '../IdeaInput/IdeaInput'
import { Sheet } from '../Sheet/Sheet'
import { SourceChip } from '../SourceChip/SourceChip'
import styles from './CaseReview.module.scss'

type SheetKind = 'you' | 'them' | 'facts' | 'rumors' | 'players' | 'docs'

function List({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null
  return (
    <section className={styles['case-review__group']}>
      <h3>{title}</h3>
      <ul>
        {items.map((item, i) => (
          <li key={i}>{item}</li>
        ))}
      </ul>
    </section>
  )
}

/** The one screen between upload and exploring: who's who, the numbers, and Start. */
export function CaseReview() {
  const { data, refresh, openDocument } = useCaseContext()
  const model = data.model!
  const { you, them } = parties(data)!
  const [sheet, setSheet] = useState<SheetKind | null>(null)
  const [settings, setSettings] = useState<ExploreSettings>(data.settings)
  const [estimate, setEstimate] = useState<Estimate | null>(null)
  const [adjusting, setAdjusting] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.estimate(data.id, settings).then(setEstimate).catch(() => setEstimate(null))
  }, [data.id, settings])

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await fn()
      refresh()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const rumors = model.facts.filter((f) => f.status === 'disputed' || f.status === 'debunked')
  const owner = (o: string) => (o === 'shared' ? 'Shared' : o === data.user_side ? 'Only you' : `Only ${them.name}`)
  const stats: { kind: SheetKind; value: number; label: string }[] = [
    { kind: 'facts', value: model.facts.length, label: 'Facts' },
    { kind: 'rumors', value: rumors.length, label: 'Disputed' },
    { kind: 'players', value: model.stakeholders.length, label: 'Players' },
    { kind: 'docs', value: data.documents.length, label: 'Documents' },
  ]

  const factRows = (facts: typeof model.facts) => (
    <ul className={styles['case-review__rows']}>
      {facts.map((f) => (
        <li key={f.id}>
          <span className={cx(styles['case-review__status'], styles[`case-review__status--${FACT_STATUS[f.status].tone}`])}>
            {FACT_STATUS[f.status].label}
          </span>
          <span className={styles['case-review__row-text']}>{f.statement}</span>
          <span className={styles['case-review__chips']}>
            {f.citations.map((c, i) => (
              <SourceChip key={i} source={c} />
            ))}
          </span>
        </li>
      ))}
    </ul>
  )

  return (
    <div className={styles['case-review']}>
      <h1 className={styles['case-review__title']}>{model.title}</h1>
      <p className={styles['case-review__summary']}>{model.summary}</p>

      <div className={styles['case-review__matchup']}>
        <button type="button" className={cx(styles['case-review__party'], styles['case-review__party--you'])} onClick={() => setSheet('you')}>
          <span className={styles['case-review__role']}>You</span>
          <span className={styles['case-review__name']}>{you.name}</span>
        </button>
        <button
          type="button"
          className={styles['case-review__swap']}
          disabled={busy}
          title="Switch sides"
          aria-label="Switch sides"
          onClick={() => act(() => api.setSide(data.id, otherPrincipal(data.user_side)))}
        >
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path d="M4 7h11l-3-3M16 13H5l3 3" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
        <button type="button" className={cx(styles['case-review__party'], styles['case-review__party--them'])} onClick={() => setSheet('them')}>
          <span className={styles['case-review__role']}>Them</span>
          <span className={styles['case-review__name']}>{them.name}</span>
        </button>
      </div>

      <div className={styles['case-review__stats']}>
        {stats.map((s) => (
          <button key={s.kind} type="button" className={styles['case-review__stat']} onClick={() => setSheet(s.kind)}>
            <span className={styles['case-review__stat-value']}>{s.value}</span>
            <span className={styles['case-review__stat-label']}>{s.label}</span>
          </button>
        ))}
      </div>

      <IdeaInput />

      <div className={styles['case-review__start']}>
        <button type="button" className={styles['case-review__go']} disabled={busy} onClick={() => act(() => api.explore(data.id, settings))}>
          Start exploring
        </button>
        <p className={styles['case-review__plan']}>
          {settings.n_sims} simulations{estimate ? ` · ~${formatUsd(estimate.explore_usd)}` : ''} ·{' '}
          <button type="button" onClick={() => setAdjusting((v) => !v)}>
            {adjusting ? 'Done' : 'Adjust'}
          </button>
        </p>
        {adjusting && (
          <div className={styles['case-review__adjust']}>
            <label>
              <span>Simulations</span>
              <input type="range" min={4} max={16} value={settings.n_sims} onChange={(e) => setSettings({ ...settings, n_sims: Number(e.target.value) })} />
              <output>{settings.n_sims}</output>
            </label>
            <label>
              <span>Rounds</span>
              <input type="range" min={3} max={12} value={settings.max_rounds} onChange={(e) => setSettings({ ...settings, max_rounds: Number(e.target.value) })} />
              <output>{settings.max_rounds}</output>
            </label>
          </div>
        )}
        {error && <p className={styles['case-review__error']}>{error}</p>}
      </div>

      {sheet === 'you' && (
        <Sheet title={you.name} subtitle="Your side" onClose={() => setSheet(null)}>
          <List title="Goals" items={you.interests} />
          <List title="Red lines" items={you.red_lines} />
          <List title="If there's no deal" items={you.batna ? [you.batna] : []} />
        </Sheet>
      )}
      {sheet === 'them' && (
        <Sheet title={them.name} subtitle="Inferred. Simulations try several versions." onClose={() => setSheet(null)}>
          <List title="Likely goals" items={them.interests} />
          <List title="Likely red lines" items={them.red_lines} />
          <List title="Unknown" items={them.unknowns} />
        </Sheet>
      )}
      {sheet === 'facts' && (
        <Sheet title="Facts" subtitle={`${model.facts.length} from your documents`} onClose={() => setSheet(null)}>
          {factRows(model.facts)}
        </Sheet>
      )}
      {sheet === 'rumors' && (
        <Sheet title="Disputed" subtitle="Conflicting or debunked claims" onClose={() => setSheet(null)}>
          {rumors.length ? factRows(rumors) : <p className={styles['case-review__empty']}>None found.</p>}
        </Sheet>
      )}
      {sheet === 'players' && (
        <Sheet title="Players" onClose={() => setSheet(null)}>
          <ul className={styles['case-review__rows']}>
            {model.stakeholders.map((s) => (
              <li key={s.id}>
                <span className={styles['case-review__row-title']}>{s.name}</span>
                <span className={styles['case-review__row-meta']}>{leaningText(data, s.leaning)}</span>
                <span className={styles['case-review__row-text']}>{s.description}</span>
              </li>
            ))}
          </ul>
          <List title="On the table" items={model.issues.map((i) => i.name)} />
        </Sheet>
      )}
      {sheet === 'docs' && (
        <Sheet title="Documents" subtitle={data.skipped_files.length ? `Skipped: ${data.skipped_files.join(', ')}` : undefined} onClose={() => setSheet(null)}>
          <ul className={styles['case-review__rows']}>
            {data.documents.map((d) => (
              <li key={d.id}>
                <button
                  type="button"
                  className={styles['case-review__doc']}
                  onClick={() => {
                    setSheet(null)
                    openDocument(d.id)
                  }}
                >
                  {d.filename}
                </button>
                <span className={styles['case-review__row-meta']}>{owner(d.owner)}</span>
              </li>
            ))}
          </ul>
        </Sheet>
      )}
    </div>
  )
}
