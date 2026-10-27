import { createContext, useContext } from 'react'
import type { Case } from '../api/caseTypes'

export interface CaseContextValue {
  data: Case
  refresh: () => Promise<void>
  openDocument: (docId: string, quote?: string | null) => void
}

export const CaseContext = createContext<CaseContextValue | null>(null)

export function useCaseContext(): CaseContextValue {
  const value = useContext(CaseContext)
  if (!value) throw new Error('useCaseContext must be used inside a case page')
  return value
}
