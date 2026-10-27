import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { Estimate, ExploreSettings, Party } from '../../api/caseTypes'
import { otherPrincipal } from '../../api/caseTypes'
import { FACT_STATUS, leaningText, parties } from '../../lib/caseHelpers'
import { cx } from '../../lib/cx'
import { formatUsd } from '../../lib/format'
import { useCaseContext } from '../../state/CaseContext'
import { BriefChat } from '../BriefChat/BriefChat'
import { Disclosure } from '../Disclosure/Disclosure'
import { SourceChip } from '../SourceChip/SourceChip'
import styles from './CaseReview.module.scss'

function List({ items, empty = 'Nothing stated.' }: { items: string[]; empty?: string }) {
  if (!items.length) return <p className={styles['case-review__empty']}>{empty}</p>
  return (
    <ul className={styles['case-review__list']}>
      {items.map((item, i) => (
        <li key={i}>{item}</li>
      ))}
    </ul>
  )
}

function PartyCard({ party, you }: { party: Party; you: boolean }) {
  return (
    <div className={cx(styles['case-review__party'], styles[`case-review__party--${you ? 'you' : 'them'}`])}>
      <span className={styles['case-review__party-role']}>{you ? 'You' : 'Across the table'}</span>
      <span className={styles['case-review__party-name']}>{party.name}</span>
      <span className={styles['case-review__party-desc']}>{party.description}</span>
    </div>
  )
}

/** "Here's what I understood": the one screen between upload and exploring. */
export function CaseReview() {
  const { data, refresh, openDocument } = useCaseContext()
  const model = data.model!
  const names = parties(data)!
  const [settings, setSettings] = useState<ExploreSettings>(data.settings)
  const [estimate, setEstimate] = useState<Estimate | null>(null)
  const [advanced, setAdvanced] = useState(false)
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

  const caution = model.facts.filter((f) => f.status === 'disputed' || f.status === 'debunked').length

  return (
    <div className={styles['case-review']}>
      <p className={styles['case-review__eyebrow']}>Here's what I understood</p>
      <h1 className={styles['case-review__title']}>{model.title}</h1>
      <p className={styles['case-review__summary']}>{model.summary}</p>

      <div className={styles['case-review__parties']}>
        <PartyCard party={names.you} you />
        <span className={styles['case-review__vs']} aria-hidden="true" />
        <PartyCard party={names.them} you={false} />
      </div>
      <button
        type="button"
        className={styles['case-review__switch']}
        disabled={busy}
        onClick={() => act(() => api.setSide(data.id, otherPrincipal(data.user_side)))}
      >
        I'm actually {names.them.name}
      </button>

      <div className={styles['case-review__sections']}>
        <Disclosure
          title="Your position"
          meta={`${names.you.interests.length} goals · ${names.you.red_lines.length} red lines`}
        >
          <h3 className={styles['case-review__subhead']}>What you want</h3>
          <List items={names.you.interests} />
          <h3 className={styles['case-review__subhead']}>Your red lines</h3>
          <List items={names.you.red_lines} />
          <h3 className={styles['case-review__subhead']}>If there's no deal</h3>
          <p className={styles['case-review__text']}>{names.you.batna || 'Not stated.'}</p>
        </Disclosure>

        <Disclosure title="What we think they want" meta={`${names.them.unknowns.length} unknowns`}>
          <p className={styles['case-review__note']}>
            You don't have their private brief, so this is inferred. Simulations will try several versions of them.
          </p>
          <h3 className={styles['case-review__subhead']}>Likely goals</h3>
          <List items={names.them.interests} />
          <h3 className={styles['case-review__subhead']}>Likely red lines</h3>
          <List items={names.them.red_lines} />
          <h3 className={styles['case-review__subhead']}>What we don't know</h3>
          <List items={names.them.unknowns} empty="Their brief appears to be included." />
        </Disclosure>

        <Disclosure
          title="Key facts"
          meta={`${model.facts.length} facts${caution ? ` · ${caution} disputed or debunked` : ''}`}
        >
          <ul className={styles['case-review__facts']}>
            {model.facts.map((f) => (
              <li key={f.id} className={styles['case-review__fact']}>
                <span className={cx(styles['case-review__status'], styles[`case-review__status--${FACT_STATUS[f.status].tone}`])}>
                  {FACT_STATUS[f.status].label}
                </span>
                <span className={styles['case-review__fact-text']}>{f.statement}</span>
                <span className={styles['case-review__chips']}>
                  {f.citations.map((c, i) => (
                    <SourceChip key={i} source={c} />
                  ))}
                </span>
              </li>
            ))}
          </ul>
        </Disclosure>

        <Disclosure title="Other players" meta={`${model.stakeholders.length}`}>
          <ul className={styles['case-review__rows']}>
            {model.stakeholders.map((s) => (
              <li key={s.id}>
                <span className={styles['case-review__row-title']}>{s.name}</span>
                <span className={styles['case-review__row-meta']}>{leaningText(data, s.leaning)}</span>
                <span className={styles['case-review__row-desc']}>{s.description}</span>
              </li>
            ))}
          </ul>
        </Disclosure>

        <Disclosure title="On the table" meta={`${model.issues.length} issues`}>
          <ul className={styles['case-review__rows']}>
            {model.issues.map((i) => (
              <li key={i.id}>
                <span className={styles['case-review__row-title']}>{i.name}</span>
                <span className={styles['case-review__row-desc']}>{i.description}</span>
              </li>
            ))}
          </ul>
        </Disclosure>

        <Disclosure title="Your documents" meta={`${data.documents.length}`}>
          <ul className={styles['case-review__rows']}>
            {data.documents.map((d) => (
              <li key={d.id}>
                <button type="button" className={styles['case-review__doc']} onClick={() => openDocument(d.id)}>
                  {d.filename}
                </button>
                <span className={styles['case-review__row-meta']}>
                  {d.owner === 'shared' ? 'Shared' : d.owner === data.user_side ? 'Only you' : `Only ${names.them.name}`}
                </span>
                {d.summary && <span className={styles['case-review__row-desc']}>{d.summary}</span>}
              </li>
            ))}
          </ul>
          {data.skipped_files.length > 0 && (
            <p className={styles['case-review__note']}>Skipped: {data.skipped_files.join(', ')}</p>
          )}
        </Disclosure>
      </div>

      <BriefChat />

      <footer className={styles['case-review__footer']}>
        <div className={styles['case-review__plan']}>
          <span>
            {settings.n_sims} simulations · up to {settings.max_rounds} rounds
            {estimate ? ` · about ${formatUsd(estimate.explore_usd)}` : ''}
          </span>
          <button type="button" className={styles['case-review__adjust']} onClick={() => setAdvanced((v) => !v)}>
            {advanced ? 'Done' : 'Adjust'}
          </button>
        </div>
        {advanced && (
          <div className={styles['case-review__advanced']}>
            <label className={styles['case-review__range']}>
              <span>Simulations</span>
              <input
                type="range"
                min={4}
                max={16}
                value={settings.n_sims}
                onChange={(e) => setSettings({ ...settings, n_sims: Number(e.target.value) })}
              />
              <output>{settings.n_sims}</output>
            </label>
            <label className={styles['case-review__range']}>
              <span>Rounds each</span>
              <input
                type="range"
                min={3}
                max={12}
                value={settings.max_rounds}
                onChange={(e) => setSettings({ ...settings, max_rounds: Number(e.target.value) })}
              />
              <output>{settings.max_rounds}</output>
            </label>
          </div>
        )}
        {error && <p className={styles['case-review__error']}>{error}</p>}
        <button
          type="button"
          className={styles['case-review__start']}
          disabled={busy}
          onClick={() => act(() => api.explore(data.id, settings))}
        >
          Start exploring
        </button>
      </footer>
    </div>
  )
}
