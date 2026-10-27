// Mirrors backend/app/schemas.py

export type RoleKey = 'a' | 'b'
export type Visibility = RoleKey | 'shared'
export type ActionType = 'propose_final_deal' | 'accept_deal' | 'reject_deal' | 'walk_away'
export type RunStatus = 'running' | 'pausing' | 'paused' | 'debriefing' | 'analyzing' | 'complete' | 'error'
export type EndReason = 'agreement' | 'walk_away' | 'max_rounds' | 'stopped' | 'error'
export type CostPhase =
  | 'turn'
  | 'debrief'
  | 'observer'
  | 'analysis'
  | 'brief'
  | 'design'
  | 'synthesis'
  | 'quiz'
  | 'graph'
  | 'strategy'
export type CostAgent = RoleKey | 'observer'

export interface RoleConfig {
  name: string
  description: string
  goals: string
  red_lines: string
  style: string
}

export interface ExtractedDocument {
  id: string
  filename: string
  text: string
  word_count: number
  est_tokens: number
}

export interface SetupDocument {
  id: string
  filename: string
  text: string
  visibility: Visibility
}

export interface RunSetup {
  roles: Record<RoleKey, RoleConfig>
  role_of_interest: RoleKey
  opening_role: RoleKey
  max_rounds: number
  documents: SetupDocument[]
  shared_context: string
  private_context: Record<RoleKey, string>
}

export interface NegotiationAction {
  type: ActionType
  deal_terms: string
  tool_use_id: string
  valid: boolean
}

export interface TranscriptEntry {
  kind: 'message' | 'coach_note'
  role: RoleKey
  round: number
  text: string
  action: NegotiationAction | null
  created_at: string
}

export interface Proposal {
  role: RoleKey
  terms: string
  round: number
}

export interface CostEntry {
  phase: CostPhase
  agent: CostAgent
  round: number | null
  model: string
  input_tokens: number
  cache_write_tokens: number
  cache_read_tokens: number
  output_tokens: number
  usd: number
  uncached_usd: number
}

export interface RoundCost {
  round: number
  a_usd: number
  b_usd: number
  total_usd: number
  cumulative_usd: number
}

export interface CostSummary {
  total_usd: number
  by_agent: Record<CostAgent, number>
  by_phase: Partial<Record<CostPhase, number>>
  by_round: RoundCost[]
  cache_savings_usd: number
}

export interface RedLineNote {
  red_line: string
  source: 'given' | 'inferred_from_documents' | 'improvised'
  held: boolean
  notes: string
}

export interface NegotiatorDebrief {
  red_lines: RedLineNote[]
  priorities_and_reasoning: string
  concessions_considered_but_withheld: string[]
  what_moved_me: string
  read_on_counterpart: string
  information_i_lacked: string[]
}

export interface Insight {
  point: string
  evidence: string
  recommendation: string
}

export interface InfoNeed {
  item: string
  why_it_matters: string
  how_to_obtain: string
}

export interface InferredAssumption {
  role: string
  assumption: string
  basis: string
  implication: string
}

export interface ObserverAnalysis {
  outcome_summary: string
  key_takeaways: string[]
  general_assessment: string
  missed_opportunities: Insight[]
  argument_gaps: Insight[]
  info_to_obtain_beforehand: InfoNeed[]
  inferred_assumptions: InferredAssumption[]
  simulation_caveats: string[]
  coach_note_effects: string
}

export interface Run {
  id: string
  created_at: string
  case_id: string | null
  experiment_id: string | null
  setup: RunSetup
  status: RunStatus
  end_reason: EndReason | null
  current_round: number
  transcript: TranscriptEntry[]
  pending_proposal: Proposal | null
  agreement_terms: string | null
  debriefs: Partial<Record<RoleKey, NegotiatorDebrief>>
  analysis: ObserverAnalysis | null
  costs: CostEntry[]
  cost_summary: CostSummary
  error: string | null
}

export interface RunListItem {
  id: string
  created_at: string
  role_names: Record<RoleKey, string>
  role_of_interest: RoleKey
  status: RunStatus
  end_reason: EndReason | null
  rounds: number
  max_rounds: number
  total_usd: number
}

// Server-sent events (see backend/app/engine.py)
export type RunEvent = { id: number } & (
  | { type: 'status'; status: RunStatus; end_reason: EndReason | null }
  | { type: 'round_start'; round: number }
  | { type: 'message_start'; role: RoleKey; round: number }
  | { type: 'token'; role: RoleKey; text: string }
  | { type: 'message_end'; entry: TranscriptEntry; pending_proposal: Proposal | null }
  | { type: 'message_discarded'; role: RoleKey }
  | { type: 'coach_note'; entry: TranscriptEntry }
  | { type: 'cost'; entry: CostEntry; summary: CostSummary }
  | { type: 'round_cost'; round_cost: RoundCost; summary: CostSummary }
  | { type: 'ended'; end_reason: EndReason; agreement_terms: string | null }
  | { type: 'debrief'; role: RoleKey; debrief: NegotiatorDebrief }
  | { type: 'analysis'; analysis: ObserverAnalysis }
  | { type: 'warning'; message: string }
  | { type: 'error'; message: string }
  | { type: 'done' }
)

export const TERMINAL_STATUSES: RunStatus[] = ['complete', 'error']

export function otherRole(role: RoleKey): RoleKey {
  return role === 'a' ? 'b' : 'a'
}
