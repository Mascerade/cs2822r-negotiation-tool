// Mirrors backend/app/case_schemas.py (stored models only). Keep the two in sync by hand.

import type { CostEntry, EndReason } from './types'

export type PrincipalKey = 'p1' | 'p2'
export type DocOwner = PrincipalKey | 'shared'
export type DocKind = 'role_brief' | 'official' | 'news' | 'social_media' | 'chat' | 'reference' | 'other'
export type FactStatus = 'established' | 'single_source' | 'disputed' | 'debunked'
export type Level = 'high' | 'medium' | 'low'
export type CaseStatus = 'analyzing' | 'ready' | 'designing' | 'simulating' | 'synthesizing' | 'explored' | 'error'
export type InsightKind = 'works' | 'counter_argument' | 'leverage' | 'risk' | 'find_out'
export type ExperimentStatus = 'queued' | 'running' | 'complete' | 'error' | 'stopped'
export type StrategyTestStatus = 'matching' | 'simulating' | 'predicting' | 'done' | 'stopped' | 'error'
export type ArtifactStatus = 'pending' | 'working' | 'ready' | 'error'
export type Stage = 'explore' | 'learn' | 'strategize'
export const STAGES: Stage[] = ['explore', 'learn', 'strategize']

export interface Citation {
  doc_id: string
  quote: string
  stance: 'supports' | 'refutes'
  verified: boolean
}

export interface CaseDocument {
  id: string
  filename: string
  text: string
  word_count: number
  est_tokens: number
  owner: DocOwner
  kind: DocKind
  summary: string
}

export interface Party {
  key: PrincipalKey
  name: string
  description: string
  interests: string[]
  red_lines: string[]
  batna: string
  unknowns: string[]
}

export interface Fact {
  id: string
  statement: string
  status: FactStatus
  importance: Level
  citations: Citation[]
}

export interface Stakeholder {
  id: string
  name: string
  description: string
  interests: string[]
  power: number
  leaning: number
}

export interface Issue {
  id: string
  name: string
  description: string
  importance: number
}

export interface CaseModel {
  title: string
  summary: string
  parties: Party[]
  facts: Fact[]
  stakeholders: Stakeholder[]
  issues: Issue[]
}

export interface CounterpartProfile {
  id: string
  label: string
  summary: string
  priorities: string[]
  red_lines: string[]
  batna: string
  style: string
  plausibility: Level
  basis: string
}

export interface Strategy {
  id: string
  name: string
  summary: string
  moves: string[]
  hypothesis: string
  source: 'designer' | 'user_test'
}

export interface SimOutcome {
  end_reason: EndReason
  agreement_terms: string | null
  rounds: number
}

export interface Experiment {
  id: string
  strategy_id: string
  profile_id: string
  opening: 'user' | 'counterpart'
  run_id: string | null
  status: ExperimentStatus
  current_round: number
  outcome: SimOutcome | null
  error: string | null
}

export interface BriefMessage {
  role: 'user' | 'assistant'
  text: string
}

export interface Confidence {
  score: number | null
  band: 'low' | 'medium' | 'high' | 'flagged'
  k: number
  n: number
  profiles_covered: number
  profiles_total: number
  doc_evidence: number
  early_read: boolean
  explanation: string
}

export interface Insight {
  id: string
  kind: InsightKind
  statement: string
  detail: string
  supporting: string[]
  contradicting: string[]
  citations: Citation[]
  confidence: Confidence
}

export interface StrategySummary {
  strategy_id: string
  takeaway: string
  deals: number
  total: number
}

export interface Synthesis {
  headline: string
  insights: Insight[]
  strategies: StrategySummary[]
}

export interface SourceRef {
  type: 'doc' | 'sim'
  doc_id: string | null
  quote: string | null
  verified: boolean
  experiment_id: string | null
  round: number | null
}

export interface QuizQuestion {
  id: string
  kind: 'true_false' | 'single_choice'
  topic: 'fact' | 'rumor' | 'counterpart' | 'insight' | 'unknown'
  prompt: string
  options: string[]
  correct_index: number
  explanation: string
  sources: SourceRef[]
  /** The same point asked another way, for the second try. Null on quizzes made before retries. */
  retry: QuizRetry | null
}

export interface QuizRetry {
  prompt: string
  options: string[]
  correct_index: number
}

export interface QuizAnswer {
  question_id: string
  choice: number
  correct: boolean
  /** 1 = the scored first pass, 2 = the second try on a missed question. */
  attempt: 1 | 2
  answered_at: string
}

export interface Quiz {
  questions: QuizQuestion[]
  answers: QuizAnswer[]
}

export type NodeKind = 'principal' | 'stakeholder' | 'issue' | 'batna'

export interface GraphNode {
  id: string
  kind: NodeKind
  label: string
  owner: PrincipalKey | null
  size: number
  leaning: number
  grounded: boolean
  note: string
  x: number
  y: number
}

export interface GraphEdge {
  id: string
  kind: 'influence' | 'coalition'
  source: string
  target: string
  strength: number
  grounded: boolean
}

export interface DealStrip {
  user_walkaway: number
  counterpart_band: [number, number]
  predicted: number
  user_walkaway_label: string
  counterpart_band_label: string
  predicted_label: string
}

export interface GraphState {
  user_side: PrincipalKey
  nodes: GraphNode[]
  edges: GraphEdge[]
  deal: DealStrip
}

export interface NodeChange {
  node_id: string
  leaning_after: number | null
  size_after: number | null
  badge: string
  reason: string
}

export interface CounterArgument {
  text: string
  experiment_id: string | null
  round: number | null
}

export interface Prediction {
  summary: string
  changes: NodeChange[]
  counter_arguments: CounterArgument[]
  deals: number
  total: number
  typical_terms: string
  after: GraphState
  confidence: Confidence
}

export interface StrategyTest {
  id: string
  text: string
  created_at: string
  status: StrategyTestStatus
  strategy: Strategy | null
  match_rationale: string
  reused_experiment_ids: string[]
  experiment_ids: string[]
  prediction: Prediction | null
  error: string | null
}

export interface ExploreSettings {
  n_sims: number
  max_rounds: number
}

export interface Case {
  id: string
  created_at: string
  status: CaseStatus
  stage: Stage
  phase_detail: string
  documents: CaseDocument[]
  skipped_files: string[]
  model: CaseModel | null
  user_side: PrincipalKey
  brief: BriefMessage[]
  settings: ExploreSettings
  profiles: CounterpartProfile[]
  strategies: Strategy[]
  experiments: Experiment[]
  synthesis: Synthesis | null
  quiz: Quiz | null
  quiz_status: ArtifactStatus
  graph: GraphState | null
  graph_status: ArtifactStatus
  strategy_tests: StrategyTest[]
  costs: CostEntry[]
  sim_costs_usd: number
  error: string | null
}

export interface CaseListItem {
  id: string
  created_at: string
  title: string
  status: CaseStatus
  stage: Stage
  user_name: string | null
  counterpart_name: string | null
  documents: number
  total_usd: number
}

export interface Estimate {
  explore_usd: number
  strategy_usd: number
}

export type CaseEvent =
  | { id: number; type: 'case_updated'; status: CaseStatus }
  | { id: number; type: 'sim_progress'; experiment_id: string; round: number; run_status: string }
  | { id: number; type: 'cost'; total_usd: number }
  | { id: number; type: 'warning'; message: string }
  | { id: number; type: 'error'; message: string }

export const otherPrincipal = (key: PrincipalKey): PrincipalKey => (key === 'p1' ? 'p2' : 'p1')

export function caseTotalUsd(c: Case): number {
  return c.costs.reduce((sum, e) => sum + e.usd, 0) + c.sim_costs_usd
}
