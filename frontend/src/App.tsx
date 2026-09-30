import { useCallback, useEffect, useState } from 'react'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { api } from './api/client'
import type { RunListItem } from './api/types'
import { AppShell } from './components/AppShell/AppShell'
import { RunPage } from './pages/RunPage'
import { SetupPage } from './pages/SetupPage'

export default function App() {
  const [runs, setRuns] = useState<RunListItem[]>([])
  const [historyError, setHistoryError] = useState<string | null>(null)
  const location = useLocation()
  const navigate = useNavigate()

  const refreshRuns = useCallback(() => {
    api
      .listRuns()
      .then((list) => {
        setRuns(list)
        setHistoryError(null)
      })
      .catch(() => setHistoryError("Couldn't reach the backend. Is it running on port 8000?"))
  }, [])

  // Refresh on navigation so statuses stay current.
  useEffect(refreshRuns, [refreshRuns, location.pathname])

  const deleteRun = async (id: string) => {
    await api.deleteRun(id)
    if (location.pathname === `/runs/${id}`) navigate('/')
    refreshRuns()
  }

  return (
    <AppShell runs={runs} historyError={historyError} onDelete={deleteRun}>
      <Routes>
        <Route path="/" element={<SetupPage onRunCreated={refreshRuns} />} />
        <Route path="/runs/:runId" element={<RunPage key={location.pathname} onRunChanged={refreshRuns} />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  )
}
