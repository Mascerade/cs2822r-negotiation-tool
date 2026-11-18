import type { Case, CounterpartProfile, Experiment } from '../api/caseTypes'
import { outcomeTone } from './caseHelpers'

// What a set of simulations can and can't tell you, worded by code from the counts alone,
// so every line on screen is true by construction (models label, code decides).

export type Tone = ReturnType<typeof outcomeTone>

export interface Evidence {
  runs: { exp: Experiment; profile: CounterpartProfile | undefined; tone: Tone }[]
  finished: number
  deals: number
  walks: number
  untested: CounterpartProfile[]
  canSay: string[]
  cantSay: string[]
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

function list(items: string[]): string {
  if (items.length <= 1) return items.join('')
  return `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`
}

export function evidenceFor(c: Case, experimentIds: string[], opts: { earlyRead?: boolean } = {}): Evidence {
  const runs = c.experiments
    .filter((e) => experimentIds.includes(e.id))
    .map((exp) => ({ exp, profile: c.profiles.find((p) => p.id === exp.profile_id), tone: outcomeTone(exp) }))
  const done = runs.filter((r) => r.tone === 'deal' || r.tone === 'walk' || r.tone === 'none')
  const deals = done.filter((r) => r.tone === 'deal').length
  const walks = done.filter((r) => r.tone === 'walk').length
  const failed = runs.filter((r) => r.tone === 'error').length
  const faced = c.profiles.filter((p) => done.some((r) => r.profile?.id === p.id))
  const untested = c.profiles.filter((p) => !faced.includes(p))

  const canSay: string[] = []
  const cantSay: string[] = []
  if (done.length) {
    canSay.push(
      `Reached a deal in ${deals} of ${plural(done.length, 'run')}${walks ? `; they walked out of ${walks}` : ''}.`,
    )
    const worked = faced.filter((p) => done.filter((r) => r.profile?.id === p.id).every((r) => r.tone === 'deal'))
    const failedWith = faced.filter((p) => done.filter((r) => r.profile?.id === p.id).every((r) => r.tone !== 'deal'))
    if (worked.length) canSay.push(`Closed against ${list(worked.map((p) => p.label))}.`)
    if (failedWith.length) canSay.push(`Did not close against ${list(failedWith.map((p) => p.label))}.`)
    const mixed = faced.filter((p) => !worked.includes(p) && !failedWith.includes(p))
    if (mixed.length) canSay.push(`Mixed against ${list(mixed.map((p) => p.label))}: it can go either way.`)
  }

  if (untested.length) cantSay.push(`How it does against ${list(untested.map((p) => p.label))}: never tested.`)
  if (done.length && done.length < 5) cantSay.push(`A success rate: ${plural(done.length, 'run')} is too few.`)
  if (opts.earlyRead) cantSay.push('The final answer: this is an early read, and more runs can change it.')
  if (failed) cantSay.push(`Anything from ${plural(failed, 'run')} that failed.`)
  cantSay.push('How the real person reacts: these are simulations against guesses at their brief.')

  return { runs, finished: done.length, deals, walks, untested, canSay, cantSay }
}

/** How much of the strategy × counterpart grid the runs cover. */
export function coverage(c: Case, experiments: Experiment[]) {
  const pairs = new Set(experiments.filter((e) => e.status === 'complete').map((e) => `${e.strategy_id}:${e.profile_id}`))
  const strategies = new Set(experiments.map((e) => e.strategy_id)).size
  return { runs: experiments.length, strategies, profiles: c.profiles.length, covered: pairs.size, possible: strategies * c.profiles.length }
}
