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
  uploadDocuments(files: File[]): Promise<ExtractedDocument[]> {
    const form = new FormData()
    for (const file of files) form.append('files', file, file.webkitRelativePath || file.name)
    return request('/api/documents', { method: 'POST', body: form })
  },
  createRun: (setup: RunSetup) => postJson<Run>('/api/runs', setup),
  listRuns: () => request<RunListItem[]>('/api/runs'),
  getRun: (id: string) => request<Run>(`/api/runs/${id}`),
  deleteRun: (id: string) => request<void>(`/api/runs/${id}`, { method: 'DELETE' }),
  pause: (id: string) => postJson<Run>(`/api/runs/${id}/pause`),
  resume: (id: string) => postJson<Run>(`/api/runs/${id}/resume`),
  stop: (id: string) => postJson<Run>(`/api/runs/${id}/stop`),
  addNote: (id: string, target_role: RoleKey, text: string) =>
    postJson<TranscriptEntry>(`/api/runs/${id}/notes`, { target_role, text }),
  eventsUrl: (id: string) => `/api/runs/${id}/events`,
}
