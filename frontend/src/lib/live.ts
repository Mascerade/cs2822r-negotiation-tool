import type { Case, GraphState, NodeChange } from '../api/caseTypes'
import type { LiveLine, LiveSession, NoteSection } from '../api/liveTypes'

// Replays a live session's labels into what the screen shows. Pure, so it can be tested and
// later run on the server unchanged: the labeler gives evidence, this code decides.

/** How sharply evidence separates the personas (softmax temperature). */
const SHARPNESS = 0.45
/** Map x per unit of leaning, matching graph_layout.py's spread between the two principals. */
const X_PER_LEANING = 0.36

export interface LivePersonaState {
  id: string
  label: string
  summary: string
  inferred: boolean
  share: number
  /** The line that most supports this persona. */
  quote: string | null
}

export interface LiveState {
  personas: LivePersonaState[]
  leader: string | null
  /** Set once a persona nobody prepared for takes the lead. */
  unexpected: { persona: string; at: number; text: string } | null
  surprises: { at: number; text: string }[]
  lessons: Record<string, { at: number; lineId: string }>
  notes: Record<NoteSection, { at: number; text: string }[]>
  graph: GraphState | null
  changes: NodeChange[]
  deal: { predicted: number; label: string } | null
}

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v))

export function replayLive(c: Case, session: LiveSession, count: number): LiveState {
  const lines = session.lines.slice(0, count)
  const score: Record<string, number> = Object.fromEntries(c.profiles.map((p) => [p.id, 0]))
  const best: Record<string, { weight: number; line: LiveLine }> = {}
  const introduced = new Set<string>()
  const state: LiveState = {
    personas: [],
    leader: null,
    unexpected: null,
    surprises: [],
    lessons: {},
    notes: { position: [], concerns: [], moved: [], open: [], next: [] },
    graph: c.graph ? structuredClone(c.graph) : null,
    changes: [],
    deal: null,
  }

  for (const line of lines) {
    const label = line.label
    if (label.new_persona) {
      introduced.add(label.new_persona)
      score[label.new_persona] ??= 0
    }
    for (const [id, weight] of Object.entries(label.personas ?? {})) {
      if (!(id in score)) continue
      score[id] += weight
      if (line.speaker === 'them' && weight > 0 && weight >= (best[id]?.weight ?? 0)) best[id] = { weight, line }
    }
    for (const id of label.lessons ?? []) state.lessons[id] ??= { at: line.at, lineId: line.id }
    if (label.surprise) state.surprises.push({ at: line.at, text: label.surprise })
    for (const note of label.notes ?? []) state.notes[note.section].push({ at: line.at, text: note.text })
    for (const change of label.map ?? []) {
      const node = state.graph?.nodes.find((n) => n.id === change.node_id)
      if (!node) continue
      if (change.leaning) {
        const before = node.leaning
        node.leaning = clamp(node.leaning + change.leaning, -1, 1)
        node.x = clamp(node.x + (node.leaning - before) * X_PER_LEANING, 0.08, 0.92)
      }
      if (change.size) node.size = clamp(node.size + change.size, 0, 1)
      state.changes = [
        ...state.changes.filter((ch) => ch.node_id !== node.id),
        { node_id: node.id, leaning_after: node.leaning, size_after: node.size, badge: change.badge, reason: line.text },
      ]
    }
    if (label.deal) state.deal = label.deal

    // Who leads now; flag the moment someone nobody prepared for takes over.
    const leader = Object.entries(score).sort((a, b) => b[1] - a[1])[0]?.[0] ?? null
    if (leader && introduced.has(leader) && !state.unexpected) {
      state.unexpected = { persona: leader, at: line.at, text: label.surprise ?? 'This is not the counterpart you prepared for.' }
    }
  }

  const ids = Object.keys(score)
  const exp = ids.map((id) => Math.exp(score[id] * SHARPNESS))
  const total = exp.reduce((a, b) => a + b, 0)
  state.personas = ids.map((id, i) => {
    const prepared = c.profiles.find((p) => p.id === id)
    const inferred = session.inferred_personas.find((p) => p.id === id)
    return {
      id,
      label: prepared?.label ?? inferred?.label ?? id,
      summary: prepared?.summary ?? inferred?.summary ?? '',
      inferred: !prepared,
      share: exp[i] / total,
      quote: best[id]?.line.text ?? null,
    }
  })
  state.leader = lines.length ? (state.personas.slice().sort((a, b) => b.share - a.share)[0]?.id ?? null) : null
  return state
}

export const NOTE_SECTIONS: { key: NoteSection; title: string }[] = [
  { key: 'position', title: 'Their position' },
  { key: 'concerns', title: 'Their concerns' },
  { key: 'moved', title: 'What moved' },
  { key: 'open', title: 'Open questions' },
  { key: 'next', title: 'Next steps' },
]

/** "mm:ss" for a session offset in seconds. */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.round(seconds))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}
