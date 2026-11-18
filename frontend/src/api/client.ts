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
import type { CaseEvent } from './caseTypes'
import { ApiError } from './errors'
import type { LiveSession } from './liveTypes'
import { mockApi } from '../mock/mockApi'
import type { RoleKey, Run, RunEvent, TranscriptEntry } from './types'

export { ApiError }

type Unsubscribe = () => void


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

const realApi = {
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
  retryFailed: (id: string) => postJson<Case>(`/api/cases/${id}/explore/retry-failed`),
  retry: (id: string) => postJson<Case>(`/api/cases/${id}/retry`),
  prepare: (id: string) => postJson<Case>(`/api/cases/${id}/prepare`),
  advance: (id: string) => postJson<Case>(`/api/cases/${id}/advance`),
  answer: (id: string, question_id: string, choice: number, attempt: 1 | 2 = 1) =>
    postJson<QuizAnswer>(`/api/cases/${id}/quiz/answers`, { question_id, choice, attempt }),
  testStrategy: (id: string, text: string) => postJson<StrategyTest>(`/api/cases/${id}/strategies`, { text }),
  stopStrategy: (id: string, testId: string) => postJson<Case>(`/api/cases/${id}/strategies/${testId}/stop`),
  // Live sessions need a streaming transcription provider on the server (docs/LIVE_SESSIONS.md).
  liveAvailable: false as boolean,
  liveSession: (_id: string): Promise<LiveSession> =>
    Promise.reject(new ApiError(501, 'Live sessions need a transcription provider. See docs/LIVE_SESSIONS.md.')),
  subscribeCase(id: string, onEvent: (event: CaseEvent) => void): Unsubscribe {
    const source = new EventSource(`/api/cases/${id}/events`)
    source.onmessage = (message) => onEvent(JSON.parse(message.data) as CaseEvent)
    return () => source.close()
  },

  // Runs (a single simulation's chat view)
  getRun: (id: string) => request<Run>(`/api/runs/${id}`),
  pause: (id: string) => postJson<Run>(`/api/runs/${id}/pause`),
  resume: (id: string) => postJson<Run>(`/api/runs/${id}/resume`),
  stop: (id: string) => postJson<Run>(`/api/runs/${id}/stop`),
  addNote: (id: string, target_role: RoleKey, text: string) =>
    postJson<TranscriptEntry>(`/api/runs/${id}/notes`, { target_role, text }),
  /** Follow a live run. `onLost` fires if the stream closes for good (e.g. the server restarted). */
  subscribeRun(id: string, onEvent: (event: RunEvent) => void, onLost: () => void): Unsubscribe {
    const source = new EventSource(`/api/runs/${id}/events`)
    source.onmessage = (message) => onEvent(JSON.parse(message.data) as RunEvent)
    source.onerror = () => {
      if (source.readyState === EventSource.CLOSED) onLost()
    }
    return () => source.close()
  },
}

export type Api = typeof realApi

/** `npm run mock` swaps in a frontend-only replay of a real case (see docs/MOCK_DEMO.md). */
export const api: Api = import.meta.env.VITE_MOCK === '1' ? mockApi : realApi
