import type { ReactNode } from 'react'
import type { Insight, ObserverAnalysis } from '../../api/types'
import styles from './AnalysisReport.module.scss'

interface Props {
  analysis: ObserverAnalysis
  focusName: string
  counterpartName: string
}

function InsightList({ items, empty }: { items: Insight[]; empty: string }) {
  if (items.length === 0) return <p className={styles['analysis__empty']}>{empty}</p>
  return (
    <ul className={styles['analysis__insights']}>
      {items.map((item, i) => (
        <li key={i} className={styles['analysis__insight']}>
          <p className={styles['analysis__point']}>{item.point}</p>
          {item.evidence && <blockquote className={styles['analysis__evidence']}>{item.evidence}</blockquote>}
          {item.recommendation && (
            <p className={styles['analysis__recommendation']}>
              <span className={styles['analysis__recommendation-lead']}>In the real negotiation: </span>
              {item.recommendation}
            </p>
          )}
        </li>
      ))}
    </ul>
  )
}

function Section({ title, lede, children }: { title: string; lede?: string; children: ReactNode }) {
  return (
    <section className={styles['analysis__section']}>
      <h3 className={styles['analysis__section-title']}>{title}</h3>
      {lede && <p className={styles['analysis__section-lede']}>{lede}</p>}
      {children}
    </section>
  )
}

export function AnalysisReport({ analysis, focusName, counterpartName }: Props) {
  return (
    <article className={styles['analysis']}>
      <header className={styles['analysis__header']}>
        <p className={styles['analysis__byline']}>Observer's analysis, written for {focusName}</p>
        <p className={styles['analysis__summary']}>{analysis.outcome_summary}</p>
      </header>

      {analysis.key_takeaways.length > 0 && (
        <section className={styles['analysis__takeaways']} aria-label="Key takeaways">
          <h3 className={styles['analysis__takeaways-title']}>What to take into the room</h3>
          <ul className={styles['analysis__takeaway-list']}>
            {analysis.key_takeaways.map((t, i) => (
              <li key={i}>{t}</li>
            ))}
          </ul>
        </section>
      )}

      <Section title="How it went">
        {analysis.general_assessment.split(/\n{2,}/).map((p, i) => (
          <p key={i} className={styles['analysis__prose']}>
            {p}
          </p>
        ))}
      </Section>

      <Section title="Missed opportunities" lede={`Moments where ${focusName} could have gained more.`}>
        <InsightList items={analysis.missed_opportunities} empty="The observer didn't flag any missed opportunities." />
      </Section>

      <Section
        title="Gaps in your argument"
        lede={`Weak points ${counterpartName} exploited, or could have.`}
      >
        <InsightList items={analysis.argument_gaps} empty="The observer didn't find gaps in the argument." />
      </Section>

      <Section title="Find out before the real negotiation">
        {analysis.info_to_obtain_beforehand.length === 0 ? (
          <p className={styles['analysis__empty']}>Nothing flagged.</p>
        ) : (
          <ul className={styles['analysis__needs']}>
            {analysis.info_to_obtain_beforehand.map((need, i) => (
              <li key={i} className={styles['analysis__need']}>
                <p className={styles['analysis__point']}>{need.item}</p>
                <p className={styles['analysis__prose']}>{need.why_it_matters}</p>
                {need.how_to_obtain && (
                  <p className={styles['analysis__how']}>
                    <span className={styles['analysis__recommendation-lead']}>How to get it: </span>
                    {need.how_to_obtain}
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section
        title="What the agents assumed"
        lede="Anything an agent inferred or improvised instead of reading it in your materials. These are the places the simulation is most likely to differ from reality."
      >
        {analysis.inferred_assumptions.length === 0 ? (
          <p className={styles['analysis__empty']}>No inferred assumptions were flagged.</p>
        ) : (
          <table className={styles['analysis__assumptions']}>
            <thead>
              <tr>
                <th scope="col">Side</th>
                <th scope="col">Assumed</th>
                <th scope="col">Based on</th>
                <th scope="col">What it means for you</th>
              </tr>
            </thead>
            <tbody>
              {analysis.inferred_assumptions.map((a, i) => (
                <tr key={i}>
                  <td>{a.role}</td>
                  <td>{a.assumption}</td>
                  <td>{a.basis}</td>
                  <td>{a.implication}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Section>

      {analysis.simulation_caveats.length > 0 && (
        <Section title="How far to trust this run">
          <ul className={styles['analysis__caveats']}>
            {analysis.simulation_caveats.map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ul>
        </Section>
      )}

      {analysis.coach_note_effects.trim() && (
        <Section title="Your coach notes">
          <p className={styles['analysis__prose']}>{analysis.coach_note_effects}</p>
        </Section>
      )}
    </article>
  )
}
