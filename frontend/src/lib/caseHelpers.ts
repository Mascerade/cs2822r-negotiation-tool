import type {
  Case,
  CounterpartProfile,
  Experiment,
  FactStatus,
  InsightKind,
  Party,
  QuizQuestion,
  QuizRetry,
  SimOutcome,
  Strategy,
} from '../api/caseTypes'
import { otherPrincipal } from '../api/caseTypes'

export function parties(c: Case): { you: Party; them: Party } | null {
  if (!c.model) return null
  const find = (key: string) => c.model!.parties.find((p) => p.key === key)!
  return { you: find(c.user_side), them: find(otherPrincipal(c.user_side)) }
}

export const strategyOf = (c: Case, e: Experiment): Strategy | undefined => c.strategies.find((s) => s.id === e.strategy_id)
export const profileOf = (c: Case, e: Experiment): CounterpartProfile | undefined =>
  c.profiles.find((p) => p.id === e.profile_id)

export function outcomeLabel(outcome: SimOutcome | null): string {
  if (!outcome) return ''
  return { agreement: 'Deal', walk_away: 'Walked away', max_rounds: 'No deal', stopped: 'Stopped', error: 'Error' }[
    outcome.end_reason
  ]
}

export const INSIGHT_KIND: Record<InsightKind, string> = {
  works: 'Works',
  counter_argument: 'Objection',
  leverage: 'Leverage',
  risk: 'Risk',
  find_out: 'Find out',
}

export const FACT_STATUS: Record<FactStatus, { label: string; tone: 'good' | 'neutral' | 'warn' | 'bad' }> = {
  established: { label: 'Confirmed', tone: 'good' },
  single_source: { label: 'One source', tone: 'neutral' },
  disputed: { label: 'Disputed', tone: 'warn' },
  debunked: { label: 'Debunked', tone: 'bad' },
}

export function isBusy(c: Case): boolean {
  return ['analyzing', 'designing', 'simulating', 'synthesizing'].includes(c.status)
}

/** "leans toward you", "neutral", ... for a -1 (p1) .. +1 (p2) leaning. */
export function leaningText(c: Case, leaning: number): string {
  const towardYou = c.user_side === 'p1' ? -leaning : leaning
  if (Math.abs(towardYou) < 0.2) return 'Neutral'
  const strength = Math.abs(towardYou) > 0.6 ? 'Strongly with' : 'Leans toward'
  return towardYou > 0 ? `${strength} you` : `${strength} them`
}

/** How a simulation ended, for coloring rings and squares. */
export function outcomeTone(e: Experiment): 'deal' | 'walk' | 'none' | 'error' | 'live' | 'idle' {
  if (e.status === 'error') return 'error'
  if (e.status === 'running') return 'live'
  if (e.status !== 'complete' || !e.outcome) return 'idle'
  return e.outcome.end_reason === 'agreement' ? 'deal' : e.outcome.end_reason === 'walk_away' ? 'walk' : 'none'
}

/** The second-try question for a missed one. Quizzes made before retries ask the original again. */
export function secondTry(q: QuizQuestion): QuizRetry {
  return q.retry ?? { prompt: q.prompt, options: q.options, correct_index: q.correct_index }
}
