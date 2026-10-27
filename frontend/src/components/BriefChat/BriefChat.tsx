import { useState } from 'react'
import { api } from '../../api/client'
import { cx } from '../../lib/cx'
import { useDictation } from '../../lib/speech'
import { useCaseContext } from '../../state/CaseContext'
import styles from './BriefChat.module.scss'

/** Optional: tell the experiment designer your own ideas before exploring, by typing or speaking. */
export function BriefChat() {
  const { data, refresh } = useCaseContext()
  const [open, setOpen] = useState(data.brief.length > 0)
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const dictation = useDictation((spoken) => setText((t) => (t ? `${t} ${spoken}` : spoken)))

  const send = async () => {
    if (!text.trim() || sending) return
    setSending(true)
    setError(null)
    try {
      await api.brief(data.id, text.trim())
      setText('')
      refresh()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSending(false)
    }
  }

  if (!open) {
    return (
      <button type="button" className={styles['brief-chat__invite']} onClick={() => setOpen(true)}>
        <span className={styles['brief-chat__invite-title']}>Have ideas of your own?</span>
        <span className={styles['brief-chat__invite-hint']}>Optional. Tell me what to try, and I'll test it.</span>
      </button>
    )
  }

  return (
    <section className={styles['brief-chat']} aria-label="Your ideas">
      <div className={styles['brief-chat__log']}>
        <p className={cx(styles['brief-chat__bubble'], styles['brief-chat__bubble--assistant'])}>
          Anything you already want to try, or worry about? I'll design the experiments around it.
        </p>
        {data.brief.map((m, i) => (
          <p key={i} className={cx(styles['brief-chat__bubble'], styles[`brief-chat__bubble--${m.role}`])}>
            {m.text}
          </p>
        ))}
        {sending && <p className={cx(styles['brief-chat__bubble'], styles['brief-chat__bubble--assistant'])}>…</p>}
      </div>
      <form
        className={styles['brief-chat__composer']}
        onSubmit={(e) => {
          e.preventDefault()
          send()
        }}
      >
        <input
          className={styles['brief-chat__input']}
          value={text}
          placeholder={dictation.listening ? 'Listening…' : 'Type or speak'}
          onChange={(e) => setText(e.target.value)}
          disabled={sending}
        />
        {dictation.supported && (
          <button
            type="button"
            className={cx(styles['brief-chat__mic'], dictation.listening && styles['brief-chat__mic--on'])}
            aria-label={dictation.listening ? 'Stop dictation' : 'Dictate'}
            aria-pressed={dictation.listening}
            onClick={dictation.toggle}
          >
            <svg viewBox="0 0 20 20" aria-hidden="true">
              <rect x="7" y="2.5" width="6" height="10" rx="3" fill="currentColor" />
              <path d="M4.5 9.5a5.5 5.5 0 0 0 11 0M10 15v2.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
          </button>
        )}
        <button type="submit" className={styles['brief-chat__send']} disabled={!text.trim() || sending}>
          Send
        </button>
      </form>
      {error && <p className={styles['brief-chat__error']}>{error}</p>}
    </section>
  )
}
