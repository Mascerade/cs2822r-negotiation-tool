// Frontend-only replay of a real case, for demos (`npm run mock`, see docs/MOCK_DEMO.md).
//
// It implements the same `api` interface as the real client, but nothing leaves the browser:
// uploads are ignored and every result comes from /mock/fixture.json, an export of a real run.
// The phases keep their loading states, just much faster than the real thing.

import type { Api } from '../api/client'
import type {
  Case,
  CaseEvent,
  CaseListItem,
  Experiment,
  ExploreSettings,
  PrincipalKey,
  QuizAnswer,
  StrategyTest,
} from '../api/caseTypes'
import { ApiError } from '../api/errors'
import type { LiveSession } from '../api/liveTypes'
import type { CostEntry, Run } from '../api/types'
import { secondTry } from '../lib/caseHelpers'
import { setMockMove } from './hint'

interface Fixture {
  case: Case
  runs: Record<string, Run>
}

const CASE_ID = 'demo'
const STORE_KEY = 'negotiaitor-mock-case'
const CONCURRENCY = 4
// Milliseconds per phase. The real ones take minutes.
const T = { analyze: 2500, design: 1800, round: 420, synthesize: 2200, map: 1000, quiz: 1800, match: 1500, predict: 1800, brief: 700 }

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))
const clone = <V>(value: V): V => structuredClone(value)

let fixturePromise: Promise<Fixture> | null = null
function fixture(): Promise<Fixture> {
  fixturePromise ??= fetch('/mock/fixture.json').then(async (response) => {
    if (!response.ok) {
      fixturePromise = null
      throw new ApiError(500, 'No demo data. Run backend/scripts/export_mock.py first (see docs/MOCK_DEMO.md).')
    }
    const data = (await response.json()) as Fixture
    setMockMove(data.case.strategy_tests[0]?.text ?? null)
    return data
  })
  return fixturePromise
}

let current: Case | null = restore()
let eventId = 0
let stopExplore = false
const stopTests = new Set<string>()
const listeners = new Set<(event: CaseEvent) => void>()

function restore(): Case | null {
  try {
    const saved = sessionStorage.getItem(STORE_KEY)
    return saved ? (JSON.parse(saved) as Case) : null
  } catch {
    return null
  }
}

function changed(): void {
  if (!current) return
  try {
    sessionStorage.setItem(STORE_KEY, JSON.stringify(current))
  } catch {
    // Storage full or blocked: the demo still works until a reload.
  }
  const event: CaseEvent = { id: eventId++, type: 'case_updated', status: current.status }
  listeners.forEach((listener) => listener(event))
}

function progress(exp: Experiment): void {
  const event: CaseEvent = { id: eventId++, type: 'sim_progress', experiment_id: exp.id, round: exp.current_round, run_status: 'running' }
  listeners.forEach((listener) => listener(event))
}

function need(id: string): Case {
  if (id !== CASE_ID || !current) throw new ApiError(404, 'Case not found')
  return current
}

function costsOf(fx: Fixture, ...phases: CostEntry['phase'][]): CostEntry[] {
  return clone(fx.case.costs.filter((c) => phases.includes(c.phase)))
}

// ------------------------------------------------------------------ phases

async function analyze(): Promise<void> {
  const fx = await fixture()
  await sleep(T.analyze)
  const c = current
  if (!c) return
  c.model = clone(fx.case.model)
  c.user_side = fx.case.user_side
  c.documents = clone(fx.case.documents)
  c.costs = costsOf(fx, 'analysis')
  c.status = 'ready'
  changed()
}

async function runSims(fx: Fixture, experiments: Experiment[], stopped: () => boolean): Promise<void> {
  const queue = [...experiments]
  const worker = async () => {
    for (let exp = queue.shift(); exp; exp = queue.shift()) {
      if (stopped()) {
        exp.status = 'stopped'
        changed()
        continue
      }
      const real = fx.case.experiments.find((e) => e.id === exp!.id)!
      exp.status = 'running'
      exp.run_id = real.run_id
      changed()
      const pace = T.round * (0.8 + (Number(exp.id.slice(1)) % 3) * 0.2)
      for (let round = 1; round <= (real.outcome?.rounds ?? 6) && !stopped(); round++) {
        exp.current_round = round
        progress(exp)
        await sleep(pace)
      }
      exp.status = stopped() ? 'stopped' : 'complete'
      exp.outcome = stopped() ? null : clone(real.outcome)
      if (current && real.run_id) current.sim_costs_usd += fx.runs[real.run_id]?.cost_summary.total_usd ?? 0
      changed()
    }
  }
  await Promise.all(Array.from({ length: CONCURRENCY }, worker))
}

async function explore(): Promise<void> {
  const fx = await fixture()
  const c = current
  if (!c) return
  stopExplore = false
  c.status = 'designing'
  changed()
  await sleep(T.design)
  const designed = fx.case.strategies.filter((s) => s.source === 'designer')
  c.profiles = clone(fx.case.profiles)
  c.strategies = clone(designed)
  c.experiments = fx.case.experiments
    .filter((e) => designed.some((s) => s.id === e.strategy_id))
    .map((e) => ({ ...clone(e), status: 'queued', run_id: null, current_round: 0, outcome: null, error: null }))
  c.costs.push(...costsOf(fx, 'design'))
  c.status = 'simulating'
  changed()
  await runSims(fx, c.experiments, () => stopExplore)

  c.status = 'synthesizing'
  changed()
  await sleep(T.synthesize)
  c.synthesis = clone(fx.case.synthesis)
  c.costs.push(...costsOf(fx, 'synthesis'))
  c.status = 'explored'
  c.quiz_status = 'working'
  c.graph_status = 'working'
  changed()
  await sleep(T.map)
  c.graph = clone(fx.case.graph)
  c.graph_status = 'ready'
  changed()
  await sleep(T.quiz - T.map)
  c.quiz = fx.case.quiz ? { ...clone(fx.case.quiz), answers: [] } : null
  c.quiz_status = 'ready'
  c.costs.push(...costsOf(fx, 'quiz', 'graph'))
  changed()
}

async function strategy(test: StrategyTest): Promise<void> {
  const fx = await fixture()
  const c = current
  const real = fx.case.strategy_tests[0]
  if (!c) return
  if (!real?.prediction || !real.strategy) {
    test.status = 'error'
    test.error = 'This demo has no recorded move.'
    changed()
    return
  }
  const stopped = () => stopTests.has(test.id)
  await sleep(T.match)
  test.strategy = clone(real.strategy)
  test.match_rationale = real.match_rationale
  if (!c.strategies.some((s) => s.id === real.strategy!.id)) c.strategies.push(clone(real.strategy))
  const finished = new Set(fx.case.experiments.filter((e) => real.experiment_ids.includes(e.id) && e.status === 'complete').map((e) => e.id))
  const batch: Experiment[] = fx.case.experiments
    .filter((e) => finished.has(e.id))
    .map((e) => ({ ...clone(e), status: 'queued', run_id: null, current_round: 0, outcome: null, error: null }))
  c.experiments = [...c.experiments.filter((e) => !finished.has(e.id)), ...batch]
  test.experiment_ids = batch.map((e) => e.id)
  test.status = 'simulating'
  changed()
  await runSims(fx, batch, stopped)
  if (stopped() && !batch.some((e) => e.status === 'complete')) {
    test.status = 'stopped'
    changed()
    return
  }
  test.status = 'predicting'
  changed()
  await sleep(T.predict)
  test.prediction = clone(real.prediction)
  test.status = 'done'
  c.costs.push(...costsOf(fx, 'strategy'))
  changed()
}

/** After a reload mid-phase, the timers are gone: restart that phase. */
let resumed = false
function resume(): void {
  if (resumed || !current) return
  resumed = true
  if (current.status === 'analyzing') void analyze()
  else if (['designing', 'simulating', 'synthesizing'].includes(current.status)) void explore()
  for (const test of current.strategy_tests) {
    if (['matching', 'simulating', 'predicting'].includes(test.status)) {
      test.status = test.prediction ? 'done' : 'stopped'
    }
  }
}

function blankCase(fx: Fixture): Case {
  return {
    ...clone(fx.case),
    id: CASE_ID,
    created_at: new Date().toISOString(),
    status: 'analyzing',
    stage: 'explore',
    phase_detail: '',
    skipped_files: [],
    model: null,
    brief: [],
    profiles: [],
    strategies: [],
    experiments: [],
    synthesis: null,
    quiz: null,
    quiz_status: 'pending',
    graph: null,
    graph_status: 'pending',
    strategy_tests: [],
    costs: [],
    sim_costs_usd: 0,
    error: null,
  }
}

function summary(c: Case): CaseListItem {
  const party = (key: PrincipalKey) => c.model?.parties.find((p) => p.key === key)?.name ?? null
  return {
    id: c.id,
    created_at: c.created_at,
    title: c.model?.title ?? 'Reading your materials',
    status: c.status,
    stage: c.stage,
    user_name: party(c.user_side),
    counterpart_name: party(c.user_side === 'p1' ? 'p2' : 'p1'),
    documents: c.documents.length,
    total_usd: c.costs.reduce((sum, e) => sum + e.usd, 0) + c.sim_costs_usd,
  }
}

const notInDemo = () => Promise.reject(new ApiError(409, 'Not available in the demo'))

// ---------------------------------------------------------------- the api

export const mockApi: Api = {
  async createCase() {
    const fx = await fixture()
    current = blankCase(fx)
    resumed = true
    changed()
    void analyze()
    return clone(current)
  },
  async listCases() {
    resume()
    return current ? [summary(current)] : []
  },
  async getCase(id: string) {
    resume()
    await fixture()
    return clone(need(id))
  },
  async deleteCase() {
    current = null
    sessionStorage.removeItem(STORE_KEY)
  },
  async setSide(id: string, side: PrincipalKey) {
    need(id).user_side = side
    changed()
    return clone(need(id))
  },
  async brief(id: string, text: string) {
    const c = need(id)
    await sleep(T.brief)
    c.brief.push({ role: 'user', text }, { role: 'assistant', text: "Got it. I'll test that." })
    changed()
    return clone(c.brief)
  },
  async estimate() {
    return { explore_usd: 2.2, strategy_usd: 1.3 }
  },
  async explore(id: string, settings: ExploreSettings) {
    const c = need(id)
    c.settings = settings
    c.status = 'designing'
    void explore()
    return clone(c)
  },
  async stopExplore(id: string) {
    stopExplore = true
    return clone(need(id))
  },
  retryFailed: async (id: string) => clone(need(id)),
  retry: async (id: string) => clone(need(id)),
  prepare: async (id: string) => clone(need(id)),
  async advance(id: string) {
    const c = need(id)
    if (c.stage === 'explore' && c.status === 'explored' && c.quiz) c.stage = 'learn'
    else if (c.stage === 'learn' && c.quiz && c.quiz.questions.every((q) => c.quiz!.answers.some((a) => a.question_id === q.id && a.attempt === 1))) {
      c.stage = 'strategize'
    } else throw new ApiError(409, 'Finish this step first')
    changed()
    return clone(c)
  },
  liveAvailable: true as boolean,
  async liveSession(id: string): Promise<LiveSession> {
    need(id)
    const response = await fetch('/mock/live.json')
    if (!response.ok) throw new ApiError(404, 'No live session recorded')
    return (await response.json()) as LiveSession
  },
  async answer(id: string, questionId: string, choice: number, attempt: 1 | 2 = 1) {
    const quiz = need(id).quiz
    const question = quiz?.questions.find((q) => q.id === questionId)
    if (!quiz || !question) throw new ApiError(409, 'Unknown question')
    const correctIndex = attempt === 2 ? secondTry(question).correct_index : question.correct_index
    const answer: QuizAnswer = { question_id: questionId, choice, correct: choice === correctIndex, attempt, answered_at: new Date().toISOString() }
    quiz.answers = [...quiz.answers.filter((a) => !(a.question_id === questionId && a.attempt === attempt)), answer]
    changed()
    return answer
  },
  async testStrategy(id: string, text: string) {
    const c = need(id)
    const test: StrategyTest = {
      id: `t${c.strategy_tests.length + 1}`,
      text,
      created_at: new Date().toISOString(),
      status: 'matching',
      strategy: null,
      match_rationale: '',
      reused_experiment_ids: [],
      experiment_ids: [],
      prediction: null,
      error: null,
    }
    c.strategy_tests.push(test)
    changed()
    void strategy(test)
    return clone(test)
  },
  async stopStrategy(id: string, testId: string) {
    stopTests.add(testId)
    return clone(need(id))
  },
  subscribeCase(_id: string, onEvent: (event: CaseEvent) => void) {
    listeners.add(onEvent)
    return () => listeners.delete(onEvent)
  },

  async getRun(id: string) {
    const run = (await fixture()).runs[id]
    if (!run) throw new ApiError(404, 'Run not found')
    return clone(run)
  },
  pause: notInDemo,
  resume: notInDemo,
  stop: notInDemo,
  addNote: notInDemo,
  // Recorded runs are always finished, so there is nothing to follow.
  subscribeRun: () => () => undefined,
}
