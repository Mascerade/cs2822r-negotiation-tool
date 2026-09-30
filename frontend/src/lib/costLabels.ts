import type { CostAgent, CostEntry, RoleKey } from '../api/types'

export function agentName(agent: CostAgent, names: Record<RoleKey, string>): string {
  return agent === 'observer' ? 'Observer' : names[agent]
}

export function phaseLabel(entry: CostEntry): string {
  if (entry.phase === 'turn') return `Round ${entry.round} message`
  if (entry.phase === 'debrief') return 'Debrief'
  return 'Analysis'
}
