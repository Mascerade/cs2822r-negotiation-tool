import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import { cx } from '../../lib/cx'
import { useCaseContext } from '../../state/CaseContext'
import { PhaseLoader } from '../PhaseLoader/PhaseLoader'
import { SourceChip } from '../SourceChip/SourceChip'
import styles from './LearnStep.module.scss'

export function LearnStep() {
  const { data, refresh } = useCaseContext()
  const navigate = useNavigate()
  const quiz = data.quiz
  const questions = useMemo(() => quiz?.questions ?? [], [quiz])
  const answered = useMemo(() => new Map((quiz?.answers ?? []).map((a) => [a.question_id, a])), [quiz])

  // Which questions this pass covers: all of them, or only the missed ones on review.
  const [pass, setPass] = useState<string[] | null>(null)
  const order = pass ?? questions.map((q) => q.id)
  // null until the user acts: then it starts at the first unanswered question (or the summary).
  const [chosenIndex, setIndex] = useState<number | null>(null)
  const [choice, setChoice] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const firstOpen = questions.findIndex((q) => !answered.has(q.id))
  const index = chosenIndex ?? (questions.length ? (firstOpen === -1 ? questions.length : firstOpen) : null)
  const current = index !== null && index < order.length ? questions.find((q) => q.id === order[index]) : undefined

  const choose = useCallback(
    (i: number) => {
      if (!current || choice !== null) return
      setIndex(index)
      setChoice(i)
      api.answer(data.id, current.id, i).then(refresh).catch(() => undefined)
    },
    [current, choice, index, data.id, refresh],
  )

  const next = useCallback(() => {
    setChoice(null)
    setIndex((i) => (i ?? 0) + 1)
  }, [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!current) return
      const n = Number(e.key)
      if (n >= 1 && n <= current.options.length) choose(n - 1)
      else if (e.key === 'Enter' && choice !== null) next()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [current, choice, choose, next])

  if (data.quiz_status === 'error') {
    return (
      <PhaseLoader title="The quiz couldn't be written" still>
        <button type="button" className={styles.learn__primary} onClick={() => api.prepare(data.id).then(refresh).catch(() => undefined)}>
          Try again
        </button>
      </PhaseLoader>
    )
  }
  if (!quiz || index === null) return <PhaseLoader title="Writing your quiz" />

  const segments = (
    <div className={styles.learn__segments} aria-hidden="true">
      {order.map((id, i) => {
        const a = answered.get(id)
        const local = i === index && choice !== null && current ? (choice === current.correct_index ? 'right' : 'wrong') : null
        const state = local ?? (pass && i >= index ? 'todo' : a ? (a.correct ? 'right' : 'wrong') : 'todo')
        return <span key={id} className={cx(styles.learn__segment, styles[`learn__segment--${state}`], i === index && state === 'todo' && styles['learn__segment--now'])} />
      })}
    </div>
  )

  if (!current) {
    const missed = questions.filter((q) => answered.get(q.id) && !answered.get(q.id)!.correct)
    const right = questions.filter((q) => answered.get(q.id)?.correct).length
    const allAnswered = questions.every((q) => answered.has(q.id))
    const advance = async () => {
      setBusy(true)
      try {
        await api.advance(data.id)
        // Wait for the new stage locally, or the route guard sends us straight back.
        await refresh()
        navigate(`/cases/${data.id}/strategize`)
      } finally {
        setBusy(false)
      }
    }
    return (
      <div className={styles.learn}>
        <p className={styles.learn__score}>
          {right}
          <span>/{questions.length}</span>
        </p>
        <p className={styles.learn__verdict}>{missed.length ? 'Worth a second look:' : 'You know the essentials.'}</p>
        {missed.length > 0 && (
          <ul className={styles.learn__missed}>
            {missed.map((q) => (
              <li key={q.id}>
                <span>{q.prompt}</span>
                <strong>{q.options[q.correct_index]}</strong>
              </li>
            ))}
          </ul>
        )}
        <div className={styles.learn__actions}>
          {data.stage === 'learn' ? (
            <button type="button" className={styles.learn__primary} disabled={!allAnswered || busy} onClick={advance}>
              Continue to strategize
            </button>
          ) : (
            <Link to={`/cases/${data.id}/strategize`} className={styles.learn__primary}>
              Back to strategize
            </Link>
          )}
          {missed.length > 0 && (
            <button
              type="button"
              className={styles.learn__quiet}
              onClick={() => {
                setPass(missed.map((q) => q.id))
                setIndex(0)
                setChoice(null)
              }}
            >
              Review misses
            </button>
          )}
        </div>
      </div>
    )
  }

  const revealed = choice !== null
  const correct = choice === current.correct_index
  return (
    <div className={styles.learn}>
      {segments}
      <h1 className={styles.learn__prompt}>{current.prompt}</h1>

      <div className={cx(styles.learn__options, current.kind === 'true_false' && styles['learn__options--pair'])}>
        {current.options.map((option, i) => (
          <button
            key={i}
            type="button"
            disabled={revealed}
            className={cx(
              styles.learn__option,
              revealed && i === current.correct_index && styles['learn__option--correct'],
              revealed && i === choice && !correct && styles['learn__option--wrong'],
            )}
            onClick={() => choose(i)}
          >
            <span className={styles.learn__key}>{i + 1}</span>
            {option}
          </button>
        ))}
      </div>

      {revealed && (
        <div className={styles.learn__reveal}>
          <p className={cx(styles.learn__result, correct ? styles['learn__result--right'] : styles['learn__result--wrong'])}>
            {correct ? 'Correct' : 'Not quite'}
          </p>
          <p className={styles.learn__explanation}>{current.explanation}</p>
          {current.sources.length > 0 && (
            <div className={styles.learn__sources}>
              {current.sources.map((s, i) => (
                <SourceChip key={i} source={s} />
              ))}
            </div>
          )}
          <button type="button" className={styles.learn__primary} onClick={next} autoFocus>
            {index + 1 < order.length ? 'Next' : 'Finish'}
          </button>
        </div>
      )}
    </div>
  )
}
