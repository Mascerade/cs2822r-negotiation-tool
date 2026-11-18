import { Link } from 'react-router-dom'
import type { LiveSession } from '../../api/liveTypes'
import { INSIGHT_KIND } from '../../lib/caseHelpers'
import { NOTE_SECTIONS, clock, type LiveState } from '../../lib/live'
import { useCaseContext } from '../../state/CaseContext'
import styles from './LiveDebrief.module.scss'

/** After the session: the notes, then what the preparation got right and what it missed. */
export function LiveDebrief({ session, live, heard, onResume }: { session: LiveSession; live: LiveState; heard: number; onResume: () => void }) {
  const { data } = useCaseContext()
  const insights = data.synthesis?.insights ?? []
  const came = insights.filter((i) => live.lessons[i.id])
  const warnings = insights.filter((i) => i.kind === 'counter_argument' || i.kind === 'risk')
  const warned = warnings.filter((i) => live.lessons[i.id])
  const leader = live.personas.find((p) => p.id === live.leader)
  const closest = live.personas.filter((p) => !p.inferred).sort((a, b) => b.share - a.share)[0]
  const duration = session.lines[Math.max(0, heard - 1)]?.at ?? 0

  return (
    <div className={styles.debrief}>
      <header className={styles.debrief__head}>
        <p className={styles.debrief__eyebrow}>Session notes · {clock(duration)}</p>
        <h1 className={styles.debrief__title}>{session.title}</h1>
      </header>

      <div className={styles.debrief__grid}>
        <section className={styles.debrief__notes}>
          {NOTE_SECTIONS.filter((s) => live.notes[s.key].length).map((s) => (
            <div key={s.key}>
              <h2>{s.title}</h2>
              <ul>
                {live.notes[s.key].map((n) => (
                  <li key={n.text}>{n.text}</li>
                ))}
              </ul>
            </div>
          ))}
        </section>

        <aside className={styles.debrief__check}>
          <h2>Prepared vs what happened</h2>
          <dl>
            <div>
              <dt>Counterpart</dt>
              <dd>
                You prepared for {data.profiles.length} versions of C. You faced{' '}
                <strong>{leader?.label ?? 'someone new'}</strong>
                {leader?.inferred && closest ? `. Closest prepared guess: ${closest.label}.` : '.'}
              </dd>
            </div>
            <div>
              <dt>Warnings that came true</dt>
              <dd>
                <strong>
                  {warned.length} of {warnings.length}
                </strong>{' '}
                objections and risks you were warned about came up.
              </dd>
            </div>
            <div>
              <dt>Lessons that came up</dt>
              <dd>
                <ul>
                  {came.map((i) => (
                    <li key={i.id}>
                      <span>{INSIGHT_KIND[i.kind]}</span>
                      {i.statement}
                    </li>
                  ))}
                </ul>
              </dd>
            </div>
            {live.surprises.length > 0 && (
              <div>
                <dt>Didn't see coming</dt>
                <dd>
                  <ul>
                    {live.surprises.map((s) => (
                      <li key={s.text}>{s.text}</li>
                    ))}
                  </ul>
                </dd>
              </div>
            )}
          </dl>
        </aside>
      </div>

      <div className={styles.debrief__actions}>
        <Link to={`/cases/${data.id}/strategize`} className={styles.debrief__primary}>
          Back to strategize
        </Link>
        {heard < session.lines.length && (
          <button type="button" className={styles.debrief__quiet} onClick={onResume}>
            Keep listening
          </button>
        )}
      </div>
    </div>
  )
}
