import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { QuizQuestion } from '../../api/caseTypes'
import { cx } from '../../lib/cx'
import { useCaseContext } from '../../state/CaseContext'
import { PhaseLoader } from '../PhaseLoader/PhaseLoader'
import { SourceChip } from '../SourceChip/SourceChip'
import styles from './LearnStep.module.scss'

const TOPIC: Record<QuizQuestion['topic'], string> = {
  fact: 'Fact',
  rumor: 'Rumor check',
  counterpart: 'About them',
  insight: 'From the simulations',
  unknown: 'Unknown',
}

export function LearnStep() {
  const { data, refresh } = useCaseContext()
  const quiz = data.quiz
  const questions = useMemo(() => quiz?.questions ?? [], [quiz])
  const answered = useMemo(() => new Map((quiz?.answers ?? []).map((a) => [a.question_id, a])), [quiz])

  // Which questions this pass covers: all of them, or only the missed ones on review.
  const [pass, setPass] = useState<string[] | null>(null)
  const order = pass ?? questions.map((q) => q.id)
  // null until the user acts: then it starts at the first unanswered question (or the summary).
  const [chosenIndex, setIndex] = useState<number | null>(null)
  const [choice, setChoice] = useState<number | null>(null)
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
      <div className={styles['learn']}>
        <p className={styles['learn__lede']}>The quiz couldn't be written.</p>
        <button
          type="button"
          className={styles['learn__primary']}
          onClick={() => api.prepare(data.id).then(refresh).catch(() => undefined)}
        >
          Try again
        </button>
      </div>
    )
  }
  if (!quiz || index === null) {
    return <PhaseLoader title="Writing your quiz" detail="Picking what matters most from your materials and the simulations." />
  }

  if (!current) {
    const missed = questions.filter((q) => answered.get(q.id) && !answered.get(q.id)!.correct)
    const right = questions.filter((q) => answered.get(q.id)?.correct).length
    return (
      <div className={styles['learn']}>
        <p className={styles['learn__eyebrow']}>Done</p>
        <h1 className={styles['learn__score']}>
          You knew {right} of {questions.length}.
        </h1>
        <p className={styles['learn__lede']}>
          {missed.length ? 'Worth another look before you go in:' : "You've got the essentials."}
        </p>
        {missed.length > 0 && (
          <ul className={styles['learn__missed']}>
            {missed.map((q) => (
              <li key={q.id}>
                <span className={styles['learn__missed-q']}>{q.prompt}</span>
                <span className={styles['learn__missed-a']}>{q.options[q.correct_index]}</span>
              </li>
            ))}
          </ul>
        )}
        <div className={styles['learn__actions']}>
          {missed.length > 0 && (
            <button
              type="button"
              className={styles['learn__secondary']}
              onClick={() => {
                setPass(missed.map((q) => q.id))
                setIndex(0)
                setChoice(null)
              }}
            >
              Review the ones I missed
            </button>
          )}
          <Link to={`/cases/${data.id}/strategize`} className={styles['learn__primary']}>
            Go to Strategize
          </Link>
        </div>
      </div>
    )
  }

  const revealed = choice !== null
  const correct = choice === current.correct_index
  return (
    <div className={styles['learn']}>
      <div className={styles['learn__progress']} aria-hidden="true">
        <span className={styles['learn__progress-fill']} style={{ transform: `scaleX(${index / order.length})` }} />
      </div>
      <p className={styles['learn__counter']}>
        {pass ? 'Review' : 'Question'} {index + 1} of {order.length} · {TOPIC[current.topic]}
      </p>
      <h1 className={styles['learn__prompt']}>{current.prompt}</h1>

      <div className={cx(styles['learn__options'], current.kind === 'true_false' && styles['learn__options--pair'])}>
        {current.options.map((option, i) => (
          <button
            key={i}
            type="button"
            disabled={revealed}
            className={cx(
              styles['learn__option'],
              revealed && i === current.correct_index && styles['learn__option--correct'],
              revealed && i === choice && !correct && styles['learn__option--wrong'],
            )}
            onClick={() => choose(i)}
          >
            <span className={styles['learn__key']}>{i + 1}</span>
            {option}
          </button>
        ))}
      </div>

      {revealed && (
        <div className={cx(styles['learn__reveal'], correct ? styles['learn__reveal--right'] : styles['learn__reveal--wrong'])}>
          <p className={styles['learn__verdict']}>{correct ? 'Correct.' : `Not quite. It's “${current.options[current.correct_index]}”.`}</p>
          <p className={styles['learn__explanation']}>{current.explanation}</p>
          {current.sources.length > 0 && (
            <div className={styles['learn__sources']}>
              {current.sources.map((s, i) => (
                <SourceChip key={i} source={s} />
              ))}
            </div>
          )}
          <button type="button" className={styles['learn__primary']} onClick={next} autoFocus>
            {index + 1 < order.length ? 'Next' : 'See how you did'}
          </button>
        </div>
      )}
    </div>
  )
}
