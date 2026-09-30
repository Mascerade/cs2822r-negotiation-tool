import { useId, useState, type DragEvent } from 'react'
import type { RoleKey, Visibility } from '../../api/types'
import { cx } from '../../lib/cx'
import { formatTokens } from '../../lib/format'
import type { DraftDocument } from '../../state/setupDraft'
import styles from './DocumentBoard.module.scss'

const ACCEPTED = ['.docx', '.pdf', '.txt', '.md']
const DOC_DRAG_TYPE = 'application/x-negotiaitor-doc'
const HAIKU_CONTEXT_WARNING = 150_000

interface Props {
  names: Record<RoleKey, string>
  documents: DraftDocument[]
  sharedContext: string
  privateContext: Record<RoleKey, string>
  tokensFor: Record<RoleKey, number>
  onUpload: (files: File[], visibility: Visibility) => Promise<void>
  onMove: (id: string, visibility: Visibility) => void
  onRemove: (id: string) => void
  onSharedContext: (value: string) => void
  onPrivateContext: (role: RoleKey, value: string) => void
}

function acceptable(file: File): boolean {
  const name = file.name.toLowerCase()
  return !name.startsWith('.') && !name.startsWith('~$') && ACCEPTED.some((ext) => name.endsWith(ext))
}

export function DocumentBoard(props: Props) {
  const { names, documents, tokensFor } = props
  const columns: Array<{ visibility: Visibility; title: string; note: string }> = [
    {
      visibility: 'a',
      title: `${names.a} only`,
      note: `Only ${names.a} reads these.`,
    },
    {
      visibility: 'shared',
      title: 'Both sides',
      note: 'Public or common knowledge. Both agents read these.',
    },
    {
      visibility: 'b',
      title: `${names.b} only`,
      note: `Only ${names.b} reads these.`,
    },
  ]

  return (
    <div className={styles['document-board']}>
      {columns.map((column) => (
        <DocumentColumn
          key={column.visibility}
          {...column}
          {...props}
          docs={documents.filter((d) => d.visibility === column.visibility)}
          tokens={column.visibility === 'shared' ? null : tokensFor[column.visibility]}
        />
      ))}
    </div>
  )
}

interface ColumnProps extends Props {
  visibility: Visibility
  title: string
  note: string
  docs: DraftDocument[]
  tokens: number | null
}

function DocumentColumn({
  visibility,
  title,
  note,
  docs,
  tokens,
  names,
  sharedContext,
  privateContext,
  onUpload,
  onMove,
  onRemove,
  onSharedContext,
  onPrivateContext,
}: ColumnProps) {
  const id = useId()
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [skipped, setSkipped] = useState<number>(0)

  const upload = async (files: File[]) => {
    const usable = files.filter(acceptable)
    setSkipped(files.length - usable.length)
    setError(null)
    if (!usable.length) return
    setBusy(true)
    try {
      await onUpload(usable, visibility)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const onDrop = (event: DragEvent) => {
    event.preventDefault()
    setDragging(false)
    const docId = event.dataTransfer.getData(DOC_DRAG_TYPE)
    if (docId) {
      onMove(docId, visibility)
      return
    }
    void upload(Array.from(event.dataTransfer.files))
  }

  const contextValue = visibility === 'shared' ? sharedContext : privateContext[visibility]
  const setContext = (value: string) =>
    visibility === 'shared' ? onSharedContext(value) : onPrivateContext(visibility, value)
  const isPrivate = visibility !== 'shared'
  const empty = docs.length === 0 && !contextValue.trim()

  return (
    <section
      className={cx(
        styles['document-board__column'],
        styles[`document-board__column--${visibility}`],
        dragging && styles['document-board__column--dragging'],
      )}
      aria-labelledby={`${id}-title`}
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false)
      }}
      onDrop={onDrop}
    >
      <header className={styles['document-board__header']}>
        <h3 id={`${id}-title`} className={styles['document-board__title']}>
          {title}
        </h3>
        <p className={styles['document-board__note']}>{note}</p>
      </header>

      <div className={styles['document-board__drop']}>
        <p className={styles['document-board__drop-text']}>
          {busy ? 'Reading files…' : 'Drop files here, or'}
        </p>
        <div className={styles['document-board__pickers']}>
          <label className={styles['document-board__picker']}>
            Choose files
            <input
              type="file"
              multiple
              accept={ACCEPTED.join(',')}
              className={styles['document-board__file-input']}
              onChange={(e) => {
                void upload(Array.from(e.target.files ?? []))
                e.target.value = ''
              }}
              disabled={busy}
            />
          </label>
          <label className={styles['document-board__picker']}>
            Choose a folder
            <input
              type="file"
              ref={(el) => el?.setAttribute('webkitdirectory', '')}
              className={styles['document-board__file-input']}
              onChange={(e) => {
                void upload(Array.from(e.target.files ?? []))
                e.target.value = ''
              }}
              disabled={busy}
            />
          </label>
        </div>
        <p className={styles['document-board__hint']}>.docx, .pdf, .txt or .md</p>
      </div>

      {error && (
        <p className={styles['document-board__error']} role="alert">
          {error}
        </p>
      )}
      {skipped > 0 && !error && (
        <p className={styles['document-board__hint']}>
          Skipped {skipped} file{skipped === 1 ? '' : 's'} that {skipped === 1 ? "isn't" : "aren't"} a supported type.
        </p>
      )}

      {docs.length > 0 && (
        <ul className={styles['document-board__list']}>
          {docs.map((doc) => (
            <DocumentRow key={doc.id} doc={doc} names={names} onMove={onMove} onRemove={onRemove} />
          ))}
        </ul>
      )}

      <div className={styles['document-board__context']}>
        <label className={styles['document-board__context-label']} htmlFor={`${id}-context`}>
          {isPrivate ? `Notes only ${names[visibility as RoleKey]} knows` : 'Background both sides know'}
        </label>
        <textarea
          id={`${id}-context`}
          className={styles['document-board__context-input']}
          rows={3}
          value={contextValue}
          onChange={(e) => setContext(e.target.value)}
          placeholder={isPrivate ? 'Paste or type private information.' : 'Paste or type the shared situation.'}
        />
      </div>

      {isPrivate && empty && (
        <p className={styles['document-board__empty']}>
          Nothing here yet. {names[visibility as RoleKey]} will negotiate from the shared information only, and the
          observer will factor that in.
        </p>
      )}

      {tokens !== null && (
        <p
          className={cx(
            styles['document-board__tokens'],
            tokens > HAIKU_CONTEXT_WARNING && styles['document-board__tokens--warning'],
          )}
        >
          {names[visibility as RoleKey]} reads about {formatTokens(tokens)} tokens
          {tokens > HAIKU_CONTEXT_WARNING && ", close to the agent's limit. Consider trimming documents."}
        </p>
      )}
    </section>
  )
}

interface RowProps {
  doc: DraftDocument
  names: Record<RoleKey, string>
  onMove: (id: string, visibility: Visibility) => void
  onRemove: (id: string) => void
}

function DocumentRow({ doc, names, onMove, onRemove }: RowProps) {
  const id = useId()
  return (
    <li
      className={styles['document-board__doc']}
      draggable
      onDragStart={(e) => {
        e.dataTransfer.setData(DOC_DRAG_TYPE, doc.id)
        e.dataTransfer.effectAllowed = 'move'
      }}
    >
      <details className={styles['document-board__doc-details']}>
        <summary className={styles['document-board__doc-summary']}>
          <span className={styles['document-board__doc-name']}>{doc.filename}</span>
          <span className={styles['document-board__doc-meta']}>{doc.word_count.toLocaleString()} words</span>
        </summary>
        <p className={styles['document-board__doc-preview']}>
          {doc.text.slice(0, 700)}
          {doc.text.length > 700 && '…'}
        </p>
      </details>
      <div className={styles['document-board__doc-actions']}>
        <label className={styles['document-board__visually-hidden']} htmlFor={`${id}-move`}>
          Who can read {doc.filename}
        </label>
        <select
          id={`${id}-move`}
          className={styles['document-board__doc-move']}
          value={doc.visibility}
          onChange={(e) => onMove(doc.id, e.target.value as Visibility)}
        >
          <option value="a">{names.a} only</option>
          <option value="shared">Both sides</option>
          <option value="b">{names.b} only</option>
        </select>
        <button
          type="button"
          className={styles['document-board__doc-remove']}
          onClick={() => onRemove(doc.id)}
          aria-label={`Remove ${doc.filename}`}
        >
          Remove
        </button>
      </div>
    </li>
  )
}
