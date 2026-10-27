import { useState } from 'react'
import { api } from '../../api/client'
import { cx } from '../../lib/cx'
import { useDictation } from '../../lib/speech'
import { useCaseContext } from '../../state/CaseContext'
import styles from './IdeaInput.module.scss'

/** Optional: tell the experiment designer what to test, typed or spoken. */
export function IdeaInput() {
  const { data, refresh } = useCaseContext()
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const dictation = useDictation((spoken) => setText((t) => (t ? `${t} ${spoken}` : spoken)))
  const ideas = data.brief.filter((m) => m.role === 'user')
  const reply = [...data.brief].reverse().find((m) => m.role === 'assistant')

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

  return (
    <div className={styles.idea}>
      <form
        className={styles.idea__field}
        onSubmit={(e) => {
          e.preventDefault()
          send()
        }}
      >
        <input
          className={styles.idea__input}
          value={text}
          placeholder={dictation.listening ? 'Listening…' : 'Anything you want tested? Optional'}
          onChange={(e) => setText(e.target.value)}
          disabled={sending}
          aria-label="Your idea"
        />
        {dictation.supported && (
          <button
            type="button"
            className={cx(styles.idea__icon, dictation.listening && styles['idea__icon--live'])}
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
        <button type="submit" className={cx(styles.idea__icon, styles['idea__icon--send'])} disabled={!text.trim() || sending} aria-label="Send">
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path d="M10 15V5M5.5 9.5 10 5l4.5 4.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </form>
      {(ideas.length > 0 || sending || error) && (
        <div className={styles.idea__log}>
          {ideas.map((m, i) => (
            <span key={i} className={styles.idea__chip}>
              {m.text}
            </span>
          ))}
          <span className={styles.idea__reply}>{error ?? (sending ? '…' : reply?.text)}</span>
        </div>
      )}
    </div>
  )
}
