import { Navigate, Route, Routes } from 'react-router-dom'
import { CasePage } from './pages/CasePage'
import { HomePage } from './pages/HomePage'
import { SimPage } from './pages/SimPage'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="/cases/:caseId/sims/:runId" element={<SimPage />} />
      <Route path="/cases/:caseId/:step?" element={<CasePage />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
