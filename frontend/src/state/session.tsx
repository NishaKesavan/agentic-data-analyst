import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'
import type { AnalysisJob, UploadMetadata } from '../types/analysis'

type SessionState = {
  upload: UploadMetadata | null
  job: AnalysisJob | null
  setUpload: (upload: UploadMetadata | null) => void
  setJob: (job: AnalysisJob | null) => void
}

const SessionContext = createContext<SessionState | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [upload, setUpload] = useState<UploadMetadata | null>(() => {
    const raw = sessionStorage.getItem('ada_upload')
    return raw ? (JSON.parse(raw) as UploadMetadata) : null
  })
  const [job, setJobState] = useState<AnalysisJob | null>(() => {
    const raw = sessionStorage.getItem('ada_job')
    return raw ? (JSON.parse(raw) as AnalysisJob) : null
  })

  const setJob = (next: AnalysisJob | null) => {
    setJobState(next)
    if (next) sessionStorage.setItem('ada_job', JSON.stringify(next))
    else sessionStorage.removeItem('ada_job')
  }

  const value = useMemo<SessionState>(
    () => ({
      upload,
      job,
      setUpload: (next) => {
        setUpload(next)
        if (next) sessionStorage.setItem('ada_upload', JSON.stringify(next))
        else sessionStorage.removeItem('ada_upload')
      },
      setJob,
    }),
    [upload, job],
  )

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

export function useSession() {
  const ctx = useContext(SessionContext)
  if (!ctx) throw new Error('useSession must be used within SessionProvider')
  return ctx
}
