import type { NegotiatorDebrief, RedLineNote, RoleKey } from '../../api/types'
import { cx } from '../../lib/cx'
import styles from './DebriefPanel.module.scss'

interface Props {
  side: RoleKey
  name: string
  debrief: NegotiatorDebrief | undefined
}

const SOURCE_TEXT: Record<RedLineNote['source'], string> = {
  given: 'Given in the role card',
  inferred_from_documents: 'Inferred from documents',
  improvised: 'Improvised',
}

function List({ items }: { items: string[] }) {
  if (!items.length) return <p className={styles['debrief__none']}>None mentioned.</p>
  return (
    <ul className={styles['debrief__list']}>
      {items.map((item, i) => (
        <li key={i}>{item}</li>
      ))}
    </ul>
  )
}

export function DebriefPanel({ side, name, debrief }: Props) {
  return (
    <details className={cx(styles['debrief'], styles[`debrief--${side}`])}>
      <summary className={styles['debrief__summary']}>{name}'s private debrief</summary>
      {!debrief ? (
        <p className={styles['debrief__none']}>This agent didn't return a debrief.</p>
      ) : (
        <div className={styles['debrief__body']}>
          <div className={styles['debrief__block']}>
            <h4 className={styles['debrief__heading']}>Red lines</h4>
            {debrief.red_lines.length === 0 ? (
              <p className={styles['debrief__none']}>None stated.</p>
            ) : (
              <ul className={styles['debrief__red-lines']}>
                {debrief.red_lines.map((line, i) => (
                  <li key={i} className={styles['debrief__red-line']}>
                    <p className={styles['debrief__red-line-text']}>{line.red_line}</p>
                    <p className={styles['debrief__tags']}>
                      <span
                        className={cx(
                          styles['debrief__tag'],
                          line.source !== 'given' && styles['debrief__tag--inferred'],
                        )}
                      >
                        {SOURCE_TEXT[line.source]}
                      </span>
                      <span className={cx(styles['debrief__tag'], !line.held && styles['debrief__tag--broken'])}>
                        {line.held ? 'Held' : 'Gave way'}
                      </span>
                    </p>
                    {line.notes && <p className={styles['debrief__text']}>{line.notes}</p>}
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div className={styles['debrief__block']}>
            <h4 className={styles['debrief__heading']}>What they were really after</h4>
            <p className={styles['debrief__text']}>{debrief.priorities_and_reasoning}</p>
          </div>
          <div className={styles['debrief__block']}>
            <h4 className={styles['debrief__heading']}>Concessions held back</h4>
            <List items={debrief.concessions_considered_but_withheld} />
          </div>
          <div className={styles['debrief__block']}>
            <h4 className={styles['debrief__heading']}>What moved them</h4>
            <p className={styles['debrief__text']}>{debrief.what_moved_me}</p>
          </div>
          <div className={styles['debrief__block']}>
            <h4 className={styles['debrief__heading']}>Their read on the other side</h4>
            <p className={styles['debrief__text']}>{debrief.read_on_counterpart}</p>
          </div>
          <div className={styles['debrief__block']}>
            <h4 className={styles['debrief__heading']}>Information they lacked</h4>
            <List items={debrief.information_i_lacked} />
          </div>
        </div>
      )}
    </details>
  )
}
