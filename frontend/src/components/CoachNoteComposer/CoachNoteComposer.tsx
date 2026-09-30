import { useId, useState, type FormEvent } from 'react'
import type { RoleKey } from '../../api/types'
import { cx } from '../../lib/cx'
import styles from './CoachNoteComposer.module.scss'

interface Props {
  names: Record<RoleKey, string>
  defaultTarget: RoleKey
  onSend: (target: RoleKey, text: string) => Promise<void>
  onResume: () => void
}

export function CoachNoteComposer({ names, defaultTarget, onSend, onResume }: Props) {
  const id = useId()
  const [target, setTarget] = useState<RoleKey>(defaultTarget)
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!text.trim()) return
    setSending(true)
    setError(null)
    try {
      await onSend(target, text.trim())
      setText('')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSending(false)
    }
  }

  return (
    <form className={styles['coach-note']} onSubmit={submit}>
      <div className={styles['coach-note__intro']}>
        <h2 className={styles['coach-note__title']}>Paused</h2>
        <p className={styles['coach-note__hint']}>
          Slip a private note to one side before they speak again. The other side won't see it.
        </p>
      </div>
      <fieldset className={styles['coach-note__targets']}>
        <legend className={styles['coach-note__legend']}>Send to</legend>
        {(['a', 'b'] as const).map((role) => (
          <label
            key={role}
            className={cx(
              styles['coach-note__target'],
              styles[`coach-note__target--${role}`],
              target === role && styles['coach-note__target--selected'],
            )}
          >
            <input
              type="radio"
              name={`${id}-target`}
              className={styles['coach-note__radio']}
              checked={target === role}
              onChange={() => setTarget(role)}
            />
            {names[role]}
          </label>
        ))}
      </fieldset>
      <label className={styles['coach-note__visually-hidden']} htmlFor={`${id}-text`}>
        Note to {names[target]}
      </label>
      <textarea
        id={`${id}-text`}
        className={styles['coach-note__input']}
        rows={3}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={`e.g. Ask what ${names[target === 'a' ? 'b' : 'a']} needs to show their own superiors.`}
        maxLength={4000}
      />
      {error && (
        <p className={styles['coach-note__error']} role="alert">
          {error}
        </p>
      )}
      <div className={styles['coach-note__actions']}>
        <button type="submit" className={styles['coach-note__send']} disabled={!text.trim() || sending}>
          {sending ? 'Sending…' : `Send note to ${names[target]}`}
        </button>
        <button type="button" className={styles['coach-note__resume']} onClick={onResume}>
          Resume
        </button>
      </div>
    </form>
  )
}
