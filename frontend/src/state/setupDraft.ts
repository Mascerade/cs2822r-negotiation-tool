import type { ExtractedDocument, RoleConfig, RoleKey, RunSetup, Visibility } from '../api/types'

export interface DraftDocument extends ExtractedDocument {
  visibility: Visibility
}

export interface SetupDraft {
  roles: Record<RoleKey, RoleConfig>
  role_of_interest: RoleKey
  opening_role: RoleKey
  max_rounds: number
  documents: DraftDocument[]
  shared_context: string
  private_context: Record<RoleKey, string>
}

export type DraftAction =
  | { type: 'role_field'; role: RoleKey; field: keyof RoleConfig; value: string }
  | { type: 'set_interest'; role: RoleKey }
  | { type: 'set_opening'; role: RoleKey }
  | { type: 'set_rounds'; value: number }
  | { type: 'add_documents'; docs: ExtractedDocument[]; visibility: Visibility }
  | { type: 'move_document'; id: string; visibility: Visibility }
  | { type: 'remove_document'; id: string }
  | { type: 'shared_context'; value: string }
  | { type: 'private_context'; role: RoleKey; value: string }
  | { type: 'replace'; draft: SetupDraft }
  | { type: 'reset' }

const emptyRole = (): RoleConfig => ({ name: '', description: '', goals: '', red_lines: '', style: '' })

export const emptyDraft = (): SetupDraft => ({
  roles: { a: emptyRole(), b: emptyRole() },
  role_of_interest: 'a',
  opening_role: 'a',
  max_rounds: 8,
  documents: [],
  shared_context: '',
  private_context: { a: '', b: '' },
})

export const MIN_ROUNDS = 1
export const MAX_ROUNDS = 30

/**
 * Add uploaded docs to a column. An exact copy already in the same column is skipped;
 * an exact copy in the other side's private column means both sides have it, so it
 * becomes shared.
 */
function addDocuments(draft: SetupDraft, docs: ExtractedDocument[], visibility: Visibility): SetupDraft {
  const documents = [...draft.documents]
  for (const doc of docs) {
    if (!doc.text.trim()) continue
    const existingIndex = documents.findIndex((d) => d.text === doc.text)
    if (existingIndex === -1) {
      documents.push({ ...doc, visibility })
      continue
    }
    const existing = documents[existingIndex]
    if (existing.visibility !== visibility && existing.visibility !== 'shared') {
      documents[existingIndex] = { ...existing, visibility: 'shared' }
    }
  }
  return { ...draft, documents }
}

export function draftReducer(draft: SetupDraft, action: DraftAction): SetupDraft {
  switch (action.type) {
    case 'role_field':
      return {
        ...draft,
        roles: { ...draft.roles, [action.role]: { ...draft.roles[action.role], [action.field]: action.value } },
      }
    case 'set_interest':
      return { ...draft, role_of_interest: action.role }
    case 'set_opening':
      return { ...draft, opening_role: action.role }
    case 'set_rounds':
      return { ...draft, max_rounds: Math.min(MAX_ROUNDS, Math.max(MIN_ROUNDS, Math.round(action.value) || MIN_ROUNDS)) }
    case 'add_documents':
      return addDocuments(draft, action.docs, action.visibility)
    case 'move_document':
      return {
        ...draft,
        documents: draft.documents.map((d) => (d.id === action.id ? { ...d, visibility: action.visibility } : d)),
      }
    case 'remove_document':
      return { ...draft, documents: draft.documents.filter((d) => d.id !== action.id) }
    case 'shared_context':
      return { ...draft, shared_context: action.value }
    case 'private_context':
      return { ...draft, private_context: { ...draft.private_context, [action.role]: action.value } }
    case 'replace':
      return action.draft
    case 'reset':
      return emptyDraft()
  }
}

export function draftToSetup(draft: SetupDraft): RunSetup {
  const trimRole = (r: RoleConfig): RoleConfig => ({
    name: r.name.trim(),
    description: r.description.trim(),
    goals: r.goals.trim(),
    red_lines: r.red_lines.trim(),
    style: r.style.trim(),
  })
  return {
    roles: { a: trimRole(draft.roles.a), b: trimRole(draft.roles.b) },
    role_of_interest: draft.role_of_interest,
    opening_role: draft.opening_role,
    max_rounds: draft.max_rounds,
    documents: draft.documents.map(({ id, filename, text, visibility }) => ({ id, filename, text, visibility })),
    shared_context: draft.shared_context,
    private_context: draft.private_context,
  }
}

export function setupToDraft(setup: RunSetup): SetupDraft {
  return {
    ...setup,
    documents: setup.documents.map((d) => ({
      ...d,
      word_count: d.text.split(/\s+/).filter(Boolean).length,
      est_tokens: estimateTokens(d.text),
    })),
  }
}

// ---------------------------------------------------------------------------
// Estimates (display only)
// ---------------------------------------------------------------------------

export function estimateTokens(text: string): number {
  return text ? Math.max(1, Math.round(text.length / 4)) : 0
}

/** Rough tokens of case material each side reads (docs + context boxes). */
export function contextTokens(draft: SetupDraft, viewer: RoleKey | null): number {
  const docs = draft.documents
    .filter((d) => viewer === null || d.visibility === 'shared' || d.visibility === viewer)
    .reduce((sum, d) => sum + d.est_tokens, 0)
  const privateCtx =
    viewer === null
      ? estimateTokens(draft.private_context.a) + estimateTokens(draft.private_context.b)
      : estimateTokens(draft.private_context[viewer])
  return docs + estimateTokens(draft.shared_context) + privateCtx
}

// Keep in sync with backend/app/config.py (default Harvard gateway models: Haiku 4.5 + Sonnet 4.6).
const HAIKU = { input: 1, output: 5, write: 1.25, read: 0.1 }
const SONNET = { input: 3, output: 15 }
const PROMPT_OVERHEAD = 1_200 // rules of play + role card
const TOKENS_PER_MESSAGE = 250
const THINKING_PER_TURN = 700 // negotiators think briefly before each message
const OBSERVER_OUTPUT = 8_000

/**
 * Upper-bound-ish estimate for a run that goes the full number of rounds.
 * Each side writes its prompt cache once, then reads it on later turns.
 */
export function estimateRunCost(draft: SetupDraft): number {
  const perMillion = (tokens: number, price: number) => (tokens * price) / 1_000_000
  let total = 0
  for (const side of ['a', 'b'] as const) {
    const system = contextTokens(draft, side) + PROMPT_OVERHEAD
    for (let turn = 0; turn < draft.max_rounds; turn++) {
      const history = turn * 2 * TOKENS_PER_MESSAGE
      total += turn === 0 ? perMillion(system, HAIKU.write) : perMillion(system, HAIKU.read)
      total += perMillion(history, HAIKU.write) + perMillion(TOKENS_PER_MESSAGE + THINKING_PER_TURN, HAIKU.output)
    }
    // Debrief
    total += perMillion(system, HAIKU.read) + perMillion(draft.max_rounds * 2 * TOKENS_PER_MESSAGE, HAIKU.input)
    total += perMillion(800, HAIKU.output)
  }
  const observerInput = contextTokens(draft, null) + draft.max_rounds * 2 * TOKENS_PER_MESSAGE + 4_000
  total += perMillion(observerInput, SONNET.input) + perMillion(OBSERVER_OUTPUT, SONNET.output)
  return total
}

// ---------------------------------------------------------------------------
// Persistence (a convenience: the draft survives a page reload)
// ---------------------------------------------------------------------------

const STORAGE_KEY = 'negotiaitor.setupDraft.v1'

export function loadDraft(): SetupDraft {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw) return { ...emptyDraft(), ...(JSON.parse(raw) as SetupDraft) }
  } catch {
    // Storage unavailable or corrupt; start fresh.
  }
  return emptyDraft()
}

export function saveDraft(draft: SetupDraft): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(draft))
  } catch {
    // Quota exceeded or storage disabled; the draft just won't persist.
  }
}
