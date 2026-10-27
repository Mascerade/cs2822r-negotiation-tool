import { Link } from 'react-router-dom'
import type { Citation, SourceRef } from '../../api/caseTypes'
import { useCaseContext } from '../../state/CaseContext'
import styles from './SourceChip.module.scss'

type Source = SourceRef | (Citation & { type?: 'doc' })

/** A small tappable reference: opens the document passage or the simulation turn. */
export function SourceChip({ source }: { source: Source }) {
  const { data, openDocument } = useCaseContext()
  if (source.type === 'sim' && 'experiment_id' in source && source.experiment_id) {
    const exp = data.experiments.find((e) => e.id === source.experiment_id)
    if (!exp?.run_id) return null
    const label = `Simulation ${exp.id.slice(1)}${source.round ? `, round ${source.round}` : ''}`
    return (
      <Link className={styles['source-chip']} to={`/cases/${data.id}/sims/${exp.run_id}`}>
        <span className={styles['source-chip__icon']} aria-hidden="true">
          ◐
        </span>
        {label}
      </Link>
    )
  }
  const docId = source.doc_id
  const doc = docId ? data.documents.find((d) => d.id === docId) : undefined
  if (!doc) return null
  return (
    <button
      type="button"
      className={styles['source-chip']}
      title={source.quote ?? undefined}
      onClick={() => openDocument(doc.id, source.quote)}
    >
      <span className={styles['source-chip__icon']} aria-hidden="true">
        ¶
      </span>
      {doc.filename.replace(/\.(docx|pdf|txt|md)$/i, '')}
      {!source.verified && <span className={styles['source-chip__unverified']}>quote not found</span>}
    </button>
  )
}
