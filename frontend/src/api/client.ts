import type {
  BriefMessage,
  Case,
  CaseListItem,
  Estimate,
  ExploreSettings,
  PrincipalKey,
  QuizAnswer,
  StrategyTest,
} from './caseTypes'
import type { ExtractedDocument, RoleKey, Run, RunListItem, RunSetup, TranscriptEntry } from './types'

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init)
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') message = body.detail
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join('; ')
    } catch {
      // Non-JSON error body; keep the status line.
    }
    throw new ApiError(response.status, message)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

function postJson<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}

export const api = {
  // Cases (v2)
  createCase(files: File[]): Promise<Case> {
    const form = new FormData()
    for (const file of files) form.append('files', file, file.webkitRelativePath || file.name)
    return request('/api/cases', { method: 'POST', body: form })
  },
  listCases: () => request<CaseListItem[]>('/api/cases'),
  getCase: (id: string) => request<Case>(`/api/cases/${id}`),
  deleteCase: (id: string) => request<void>(`/api/cases/${id}`, { method: 'DELETE' }),
  setSide: (id: string, side: PrincipalKey) => postJson<Case>(`/api/cases/${id}/side`, { side }),
  brief: (id: string, text: string) => postJson<BriefMessage[]>(`/api/cases/${id}/brief`, { text }),
  estimate: (id: string, settings: ExploreSettings) =>
    request<Estimate>(`/api/cases/${id}/estimate?n_sims=${settings.n_sims}&max_rounds=${settings.max_rounds}`),
  explore: (id: string, settings: ExploreSettings) => postJson<Case>(`/api/cases/${id}/explore`, settings),
  stopExplore: (id: string) => postJson<Case>(`/api/cases/${id}/explore/stop`),
  retry: (id: string) => postJson<Case>(`/api/cases/${id}/retry`),
  prepare: (id: string) => postJson<Case>(`/api/cases/${id}/prepare`),
  answer: (id: string, question_id: string, choice: number) =>
    postJson<QuizAnswer>(`/api/cases/${id}/quiz/answers`, { question_id, choice }),
  testStrategy: (id: string, text: string) => postJson<StrategyTest>(`/api/cases/${id}/strategies`, { text }),
  stopStrategy: (id: string, testId: string) => postJson<Case>(`/api/cases/${id}/strategies/${testId}/stop`),
  caseEventsUrl: (id: string) => `/api/cases/${id}/events`,

  // v1 setup flow (removed with the v1 pages)
  uploadDocuments(files: File[]): Promise<ExtractedDocument[]> {
    const form = new FormData()
    for (const file of files) form.append('files', file, file.webkitRelativePath || file.name)
    return request('/api/documents', { method: 'POST', body: form })
  },
  createRun: (setup: RunSetup) => postJson<Run>('/api/runs', setup),
  listRuns: () => request<RunListItem[]>('/api/runs'),
  deleteRun: (id: string) => request<void>(`/api/runs/${id}`, { method: 'DELETE' }),

  // Runs (a single simulation's chat view)
  getRun: (id: string) => request<Run>(`/api/runs/${id}`),
  pause: (id: string) => postJson<Run>(`/api/runs/${id}/pause`),
  resume: (id: string) => postJson<Run>(`/api/runs/${id}/resume`),
  stop: (id: string) => postJson<Run>(`/api/runs/${id}/stop`),
  addNote: (id: string, target_role: RoleKey, text: string) =>
    postJson<TranscriptEntry>(`/api/runs/${id}/notes`, { target_role, text }),
  eventsUrl: (id: string) => `/api/runs/${id}/events`,
}
