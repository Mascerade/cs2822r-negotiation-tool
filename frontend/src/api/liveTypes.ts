// A live session: what was said, line by line, and what the labeler made of each line.
// The labeler (Claude Haiku 5.5) only labels; lib/live.ts turns labels into the screen.

export type LiveSpeaker = 'them' | 'you'

export type NoteSection = 'position' | 'concerns' | 'moved' | 'open' | 'next'

export interface LiveNote {
  section: NoteSection
  text: string
}

export interface LiveMapChange {
  node_id: string
  /** Added to the node's leaning (-1 with you .. +1 with them). */
  leaning?: number
  /** Added to the node's size (power), 0..1. */
  size?: number
  badge: string
}

export interface LiveLabel {
  /** Evidence for each counterpart persona: positive fits, negative contradicts. */
  personas?: Record<string, number>
  /** A persona none of the prepared guesses covered, introduced by this line. */
  new_persona?: string
  /** Lessons (insight ids) that came up. */
  lessons?: string[]
  /** Something the preparation did not predict. */
  surprise?: string
  notes?: LiveNote[]
  map?: LiveMapChange[]
  deal?: { predicted: number; label: string }
}

export interface LiveLine {
  id: string
  /** Seconds from the start of the session. */
  at: number
  speaker: LiveSpeaker
  text: string
  label: LiveLabel
}

export interface LivePersona {
  id: string
  label: string
  summary: string
  priorities: string[]
  red_lines: string[]
}

export interface LiveSession {
  title: string
  inferred_personas: LivePersona[]
  lines: LiveLine[]
}
