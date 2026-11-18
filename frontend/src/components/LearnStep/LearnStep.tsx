import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import type { QuizQuestion, QuizRetry } from '../../api/caseTypes'
import { secondTry } from '../../lib/caseHelpers'
import { cx } from '../../lib/cx'
import { useCaseContext } from '../../state/CaseContext'
import { PhaseLoader } from '../PhaseLoader/PhaseLoader'
import { SourceChip } from '../SourceChip/SourceChip'
import styles from './LearnStep.module.scss'

// The first pass is the score. Then each miss gets a review: read why, then answer the same
// point asked a new way. "Mastered" counts first-try rights plus misses fixed on review.
type Review = { ids: string[]; index: number; phase: 'recap' | 'ask'; results: Record<string, boolean> }

export function LearnStep() {
  const { data, refresh } = useCaseContext()
  const navigate = useNavigate()
  const quiz = data.quiz
  const questions = useMemo(() => quiz?.questions ?? [], [quiz])
  const first = useMemo(() => new Map((quiz?.answers ?? []).filter((a) => a.attempt !== 2).map((a) => [a.question_id, a])), [quiz])
  const second = useMemo(() => new Map((quiz?.answers ?? []).filter((a) => a.attempt === 2).map((a) => [a.question_id, a])), [quiz])

  // null until the user acts: then it starts at the first unanswered question (or the summary).
  const [chosenIndex, setIndex] = useState<number | null>(null)
  const [choice, setChoice] = useState<number | null>(null)
  const [review, setReview] = useState<Review | null>(null)
  const [busy, setBusy] = useState(false)

  const firstOpen = questions.findIndex((q) => !first.has(q.id))
  const index = chosenIndex ?? (questions.length ? (firstOpen === -1 ? questions.length : firstOpen) : null)
  const reviewing = review ? questions.find((q) => q.id === review.ids[review.index]) : undefined
  const current = review ? undefined : index !== null && index < questions.length ? questions[index] : undefined
  // What is on screen to answer: a first-pass question, or a review question in its "ask" phase.
  const asking: QuizRetry | undefined = current ?? (reviewing && review?.phase === 'ask' ? secondTry(reviewing) : undefined)

  const choose = useCallback(
    (i: number) => {
      if (!asking || choice !== null) return
      setChoice(i)
      if (current) {
        setIndex(index)
        api.answer(data.id, current.id, i).then(refresh).catch(() => undefined)
      } else if (reviewing && review) {
        setReview({ ...review, results: { ...review.results, [reviewing.id]: i === asking.correct_index } })
        api.answer(data.id, reviewing.id, i, 2).then(refresh).catch(() => undefined)
      }
    },
    [asking, choice, current, index, reviewing, review, data.id, refresh],
  )

  const next = useCallback(() => {
    setChoice(null)
    if (!review) {
      setIndex((i) => (i ?? 0) + 1)
    } else if (review.phase === 'recap') {
      setReview({ ...review, phase: 'ask' })
    } else if (review.index + 1 < review.ids.length) {
      setReview({ ...review, index: review.index + 1, phase: 'recap' })
    } else {
      setReview(null)
      setIndex(questions.length)
    }
  }, [review, questions.length])

  const startReview = (ids: string[]) => {
    setChoice(null)
    setReview({ ids, index: 0, phase: 'recap', results: {} })
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const n = Number(e.key)
      if (asking && choice === null && n >= 1 && n <= asking.options.length) choose(n - 1)
      else if (e.key === 'Enter' && (choice !== null || review?.phase === 'recap')) next()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [asking, choice, choose, next, review])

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

  const segments = (ids: string[], at: number, result: (id: string) => boolean | undefined) => (
    <div className={styles.learn__segments} aria-hidden="true">
      {ids.map((id, i) => {
        const r = i === at && choice !== null && asking ? choice === asking.correct_index : result(id)
        const state = r === undefined ? (i === at ? 'now' : 'todo') : r ? 'right' : 'wrong'
        return <span key={id} className={cx(styles.learn__segment, styles[`learn__segment--${state}`])} />
      })}
    </div>
  )

  // ------------------------------------------------------------------ review: recap
  if (review && reviewing && review.phase === 'recap') {
    return (
      <div className={styles.learn}>
        {segments(review.ids, review.index, (id) => review.results[id])}
        <p className={styles.learn__eyebrow}>
          Review {review.index + 1} of {review.ids.length} · you missed this
        </p>
        <p className={styles.learn__was}>{reviewing.prompt}</p>
        <h1 className={styles.learn__prompt}>{reviewing.options[reviewing.correct_index]}</h1>
        <p className={styles.learn__explanation}>{reviewing.explanation}</p>
        <Sources q={reviewing} />
        <button type="button" className={styles.learn__primary} onClick={next} autoFocus>
          Ask me again
        </button>
      </div>
    )
  }

  // ------------------------------------------------------------------ summary
  if (!asking) {
    const missed = questions.filter((q) => first.get(q.id) && !first.get(q.id)!.correct)
    const right = questions.length - missed.length - questions.filter((q) => !first.has(q.id)).length
    const fixed = missed.filter((q) => second.get(q.id)?.correct)
    const still = missed.filter((q) => !second.get(q.id)?.correct)
    const reviewed = missed.some((q) => second.has(q.id))
    const allAnswered = questions.every((q) => first.has(q.id))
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
    const continueButton = (primary: boolean) =>
      data.stage === 'learn' ? (
        <button type="button" className={primary ? styles.learn__primary : styles.learn__quiet} disabled={!allAnswered || busy} onClick={advance}>
          Continue to strategize
        </button>
      ) : (
        <Link to={`/cases/${data.id}/strategize`} className={primary ? styles.learn__primary : styles.learn__quiet}>
          Back to strategize
        </Link>
      )

    if (!reviewed) {
      return (
        <div className={styles.learn}>
          <p className={styles.learn__eyebrow}>First try</p>
          <p className={styles.learn__score}>
            {right}
            <span>/{questions.length}</span>
          </p>
          <p className={styles.learn__verdict}>
            {missed.length
              ? `You missed ${missed.length}. For each one, read why, then answer it asked a new way.`
              : 'You know the essentials.'}
          </p>
          <div className={styles.learn__actions}>
            {missed.length > 0 && (
              <button type="button" className={styles.learn__primary} onClick={() => startReview(missed.map((q) => q.id))}>
                Review what you missed
              </button>
            )}
            {continueButton(missed.length === 0)}
          </div>
        </div>
      )
    }

    const mastered = right + fixed.length
    return (
      <div className={styles.learn}>
        <p className={styles.learn__eyebrow}>Mastered</p>
        <p className={styles.learn__score}>
          {mastered}
          <span>/{questions.length}</span>
        </p>
        <div className={styles.learn__mastery} aria-hidden="true">
          {questions.map((q) => {
            const state = first.get(q.id)?.correct ? 'right' : second.get(q.id)?.correct ? 'fixed' : 'wrong'
            return <span key={q.id} className={cx(styles.learn__segment, styles[`learn__segment--${state}`])} />
          })}
        </div>
        <p className={styles.learn__legend}>
          <span className={styles['learn__legend--right']}>{right} first try</span>
          <span className={styles['learn__legend--fixed']}>{fixed.length} fixed on review</span>
          {still.length > 0 && <span className={styles['learn__legend--wrong']}>{still.length} still to learn</span>}
        </p>
        {still.length > 0 && (
          <ul className={styles.learn__missed}>
            {still.map((q) => (
              <li key={q.id}>
                <span>{q.prompt}</span>
                <strong>{q.options[q.correct_index]}</strong>
              </li>
            ))}
          </ul>
        )}
        <div className={styles.learn__actions}>
          {continueButton(true)}
          {still.length > 0 && (
            <button type="button" className={styles.learn__quiet} onClick={() => startReview(still.map((q) => q.id))}>
              Review these again
            </button>
          )}
        </div>
      </div>
    )
  }

  // ------------------------------------------------------------------ a question (first pass or review)
  const revealed = choice !== null
  const correct = choice === asking.correct_index
  const source = current ?? reviewing!
  const isTrueFalse = asking.options.length === 2 && asking.options[0] === 'True' && asking.options[1] === 'False'
  const last = review ? review.index + 1 >= review.ids.length : index + 1 >= questions.length
  return (
    <div className={styles.learn}>
      {review
        ? segments(review.ids, review.index, (id) => review.results[id])
        : segments(
            questions.map((q) => q.id),
            index,
            (id) => first.get(id)?.correct,
          )}
      {review && (
        <p className={styles.learn__eyebrow}>
          Review {review.index + 1} of {review.ids.length} · asked a new way
        </p>
      )}
      <h1 className={styles.learn__prompt}>{asking.prompt}</h1>

      <div className={cx(styles.learn__options, isTrueFalse && styles['learn__options--pair'])}>
        {asking.options.map((option, i) => (
          <button
            key={i}
            type="button"
            disabled={revealed}
            className={cx(
              styles.learn__option,
              revealed && i === asking.correct_index && styles['learn__option--correct'],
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
            {review ? (correct ? 'Got it this time' : 'Still not it') : correct ? 'Correct' : 'Not quite'}
          </p>
          {review ? (
            !correct && <p className={styles.learn__explanation}>The answer: {asking.options[asking.correct_index]}.</p>
          ) : (
            <>
              <p className={styles.learn__explanation}>{source.explanation}</p>
              <Sources q={source} />
            </>
          )}
          <button type="button" className={styles.learn__primary} onClick={next} autoFocus>
            {last ? 'Finish' : 'Next'}
          </button>
        </div>
      )}
    </div>
  )
}

function Sources({ q }: { q: QuizQuestion }) {
  if (q.sources.length === 0) return null
  return (
    <div className={styles.learn__sources}>
      {q.sources.map((s, i) => (
        <SourceChip key={i} source={s} />
      ))}
    </div>
  )
}
