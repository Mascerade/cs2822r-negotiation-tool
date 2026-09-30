import { useEffect, useMemo, useReducer, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { RoleKey, Visibility } from '../api/types'
import { DocumentBoard } from '../components/DocumentBoard/DocumentBoard'
import { RoleCard } from '../components/RoleCard/RoleCard'
import { TableSettings } from '../components/TableSettings/TableSettings'
import {
  contextTokens,
  draftReducer,
  draftToSetup,
  estimateRunCost,
  loadDraft,
  saveDraft,
  setupToDraft,
} from '../state/setupDraft'
import styles from './SetupPage.module.scss'

interface Props {
  onRunCreated: () => void
}

export function SetupPage({ onRunCreated }: Props) {
  const [draft, dispatch] = useReducer(draftReducer, undefined, loadDraft)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()

  useEffect(() => saveDraft(draft), [draft])

  // "Reuse setup" from the history sidebar lands here with ?from=<run id>.
  const cloneFrom = params.get('from')
  useEffect(() => {
    if (!cloneFrom) return
    api
      .getRun(cloneFrom)
      .then((run) => {
        dispatch({ type: 'replace', draft: setupToDraft(run.setup) })
        setNotice(`Loaded the setup from ${run.setup.roles.a.name} and ${run.setup.roles.b.name}.`)
      })
      .catch((e: Error) => setError(`Could not load that setup: ${e.message}`))
      .finally(() => setParams({}, { replace: true }))
  }, [cloneFrom, setParams])

  const names: Record<RoleKey, string> = {
    a: draft.roles.a.name.trim() || 'Side A',
    b: draft.roles.b.name.trim() || 'Side B',
  }
  const tokensFor = useMemo(() => ({ a: contextTokens(draft, 'a'), b: contextTokens(draft, 'b') }), [draft])
  const estimate = useMemo(() => estimateRunCost(draft), [draft])

  const missing: string[] = []
  if (!draft.roles.a.name.trim()) missing.push('a name for side A')
  if (!draft.roles.b.name.trim()) missing.push('a name for side B')
  const hasMaterial =
    draft.documents.length > 0 ||
    draft.shared_context.trim() ||
    draft.private_context.a.trim() ||
    draft.private_context.b.trim()
  if (!hasMaterial) missing.push('at least one document or some background text')

  const upload = async (files: File[], visibility: Visibility) => {
    const docs = await api.uploadDocuments(files)
    dispatch({ type: 'add_documents', docs, visibility })
  }

  const start = async () => {
    setError(null)
    setStarting(true)
    try {
      const run = await api.createRun(draftToSetup(draft))
      onRunCreated()
      navigate(`/runs/${run.id}`)
    } catch (e) {
      setError((e as Error).message)
      setStarting(false)
    }
  }

  const renderSeat = (side: RoleKey) => (
    <div className={styles[`setup-page__seat--${side}`]}>
      <RoleCard
        side={side}
        role={draft.roles[side]}
        counterpartName={draft.roles[side === 'a' ? 'b' : 'a'].name.trim()}
        isInterest={draft.role_of_interest === side}
        onChange={(field, value) => dispatch({ type: 'role_field', role: side, field, value })}
        onStar={() => dispatch({ type: 'set_interest', role: side })}
      />
    </div>
  )

  return (
    <div className={styles['setup-page']}>
      <header className={styles['setup-page__intro']}>
        <h1 className={styles['setup-page__title']}>Set the table</h1>
        <p className={styles['setup-page__lede']}>
          Two AI agents negotiate using your case materials, one for each side. When they finish, an observer reviews
          how the side you'll play did: missed openings, weak arguments, and what to find out first.
        </p>
      </header>

      {notice && (
        <p className={styles['setup-page__notice']} role="status">
          {notice}
          <button type="button" className={styles['setup-page__notice-close']} onClick={() => setNotice(null)}>
            Dismiss
          </button>
        </p>
      )}

      <div className={styles['setup-page__table']}>
        {renderSeat('a')}
        <div className={styles['setup-page__center']}>
          <TableSettings
            names={names}
            openingRole={draft.opening_role}
            maxRounds={draft.max_rounds}
            estimatedCost={estimate}
            onOpeningChange={(role) => dispatch({ type: 'set_opening', role })}
            onRoundsChange={(value) => dispatch({ type: 'set_rounds', value })}
          />
        </div>
        {renderSeat('b')}
      </div>

      <section className={styles['setup-page__materials']} aria-labelledby="materials-title">
        <div className={styles['setup-page__section-head']}>
          <h2 id="materials-title" className={styles['setup-page__section-title']}>
            Case materials
          </h2>
          <p className={styles['setup-page__section-lede']}>
            Put each document in the column for whoever has it. The observer reads all of them. You can drag documents
            between columns.
          </p>
        </div>
        <DocumentBoard
          names={names}
          documents={draft.documents}
          sharedContext={draft.shared_context}
          privateContext={draft.private_context}
          tokensFor={tokensFor}
          onUpload={upload}
          onMove={(id, visibility) => dispatch({ type: 'move_document', id, visibility })}
          onRemove={(id) => dispatch({ type: 'remove_document', id })}
          onSharedContext={(value) => dispatch({ type: 'shared_context', value })}
          onPrivateContext={(role, value) => dispatch({ type: 'private_context', role, value })}
        />
      </section>

      <footer className={styles['setup-page__footer']}>
        <div className={styles['setup-page__status']}>
          {error ? (
            <p className={styles['setup-page__error']} role="alert">
              {error}
            </p>
          ) : missing.length > 0 ? (
            <p className={styles['setup-page__missing']}>To start, add {missing.join(', ')}.</p>
          ) : (
            <p className={styles['setup-page__ready']}>
              You play <strong>{names[draft.role_of_interest]}</strong>. {names[draft.opening_role]} opens, with up to{' '}
              {draft.max_rounds} round{draft.max_rounds === 1 ? '' : 's'}.
            </p>
          )}
        </div>
        <div className={styles['setup-page__actions']}>
          <button type="button" className={styles['setup-page__clear']} onClick={() => dispatch({ type: 'reset' })}>
            Clear setup
          </button>
          <button
            type="button"
            className={styles['setup-page__start']}
            disabled={missing.length > 0 || starting}
            onClick={start}
          >
            {starting ? 'Starting…' : 'Start negotiation'}
          </button>
        </div>
      </footer>
    </div>
  )
}
