import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError, getAnalysisJob, startAnalysis } from '../api/client'
import { ProgressTracker } from '../components/ProgressTracker'
import { useSession } from '../state/session'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

export function AnalysisPage() {
  const navigate = useNavigate()
  const { upload, job, setJob } = useSession()
  const [error, setError] = useState<string | null>(null)
  const [starting, setStarting] = useState(false)
  const [staleJob, setStaleJob] = useState(false)
  const [tracing, setTracing] = useState<{
    enabled?: boolean
    project?: string
    ui_url?: string
  } | null>(null)
  const autoRestarted = useRef(false)

  useEffect(() => {
    let cancelled = false
    fetch(`${API_BASE}/api/analysis/tracing/status`)
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => {
        if (!cancelled && data) setTracing(data)
      })
      .catch(() => {
        /* optional */
      })
    return () => {
      cancelled = true
    }
  }, [])

  const restart = async () => {
    if (!upload) return
    setStarting(true)
    setError(null)
    setStaleJob(false)
    try {
      const next = await startAnalysis(upload.file_id)
      setJob(next)
    } catch (err) {
      if (
        err instanceof ApiError &&
        (err.status === 404 || err.message.toLowerCase().includes('no uploaded file'))
      ) {
        setError('Uploaded file is no longer on the server. Please upload again.')
      } else {
        setError(err instanceof Error ? err.message : 'Could not start analysis')
      }
    } finally {
      setStarting(false)
    }
  }

  useEffect(() => {
    if (!job?.job_id) return

    let cancelled = false

    const tick = async () => {
      try {
        const next = await getAnalysisJob(job.job_id)
        if (cancelled) return
        setStaleJob(false)
        setError(null)
        setJob(next)
        if (next.status === 'completed') {
          navigate('/results')
        }
      } catch (err) {
        if (cancelled) return
        if (err instanceof ApiError && err.status === 404) {
          setJob(null)
          setStaleJob(true)
          // Auto-start a fresh run once if the upload still exists
          if (upload && !autoRestarted.current) {
            autoRestarted.current = true
            setError('Previous job expired after a server restart. Starting a new analysis…')
            try {
              const next = await startAnalysis(upload.file_id)
              if (!cancelled) {
                setError(null)
                setStaleJob(false)
                setJob(next)
              }
            } catch (startErr) {
              if (!cancelled) {
                setError(
                  startErr instanceof Error
                    ? startErr.message
                    : 'Could not restart analysis. Click Run analysis or re-upload.',
                )
              }
            }
          } else if (!cancelled) {
            setError('Previous analysis job expired. Click Run analysis to start again.')
          }
          return
        }
        setError(err instanceof Error ? err.message : 'Polling failed')
      }
    }

    tick()

    if (job.status === 'completed' || job.status === 'failed') {
      return () => {
        cancelled = true
      }
    }

    const id = window.setInterval(tick, 1500)
    return () => {
      cancelled = true
      window.clearInterval(id)
    }
  }, [job?.job_id, job?.status, navigate, setJob, upload])

  if (!upload) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
        <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-6 backdrop-blur">
          <h1 className="display text-2xl font-semibold">No upload yet</h1>
          <p className="mt-2 text-[var(--muted)]">Upload a dataset to start the LangGraph pipeline.</p>
          <Link to="/upload" className="mt-4 inline-block text-[var(--accent)] underline">
            Go to upload
          </Link>
        </div>
      </main>
    )
  }

  return (
    <main className="mx-auto max-w-3xl space-y-4 px-4 py-10 sm:px-6">
      <div className="rounded-2xl border border-[var(--line)] bg-white/60 px-4 py-3 text-sm text-[var(--muted)] backdrop-blur">
        File <span className="font-semibold text-[var(--ink)]">{upload.filename}</span> · job{' '}
        <span className="font-mono text-xs text-[var(--ink)]">{job?.job_id ?? 'not started'}</span>
        {tracing ? (
          <span className="mt-1 block">
            LangSmith:{' '}
            {tracing.enabled ? (
              <>
                <span className="font-semibold text-[var(--ok,#15803d)]">on</span>
                {tracing.project ? ` · project ${tracing.project}` : ''}
                {tracing.ui_url ? (
                  <>
                    {' '}
                    ·{' '}
                    <a
                      href={tracing.ui_url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-[var(--accent)] underline"
                    >
                      open traces
                    </a>
                  </>
                ) : null}
              </>
            ) : (
              <span>
                off — set <code className="text-xs">LANGCHAIN_TRACING_V2=true</code> and{' '}
                <code className="text-xs">LANGCHAIN_API_KEY</code> in backend/.env
              </span>
            )}
          </span>
        ) : null}
      </div>

      {job?.result?.supervisor?.rationale || job?.warnings?.some((w) => w.startsWith('Supervisor:')) ? (
        <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] px-4 py-3 text-sm backdrop-blur">
          <p className="font-semibold text-[var(--ink)]">Supervisor plan</p>
          <p className="mt-1 text-[var(--muted)]">
            {job.result?.supervisor?.rationale ||
              job.warnings?.find((w) => w.startsWith('Supervisor:'))?.replace(/^Supervisor:\s*/, '')}
          </p>
          {job.result?.supervisor?.next_actions?.length ? (
            <p className="mt-2 text-xs text-[var(--muted)]">
              Next: {job.result.supervisor.next_actions.join(' → ')}
            </p>
          ) : null}
        </div>
      ) : null}

      {job ? (
        <ProgressTracker stages={job.stages} currentStage={job.current_stage} />
      ) : (
        <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-6 backdrop-blur">
          <p className="text-[var(--muted)]">
            {staleJob
              ? 'Your previous job expired after a server restart.'
              : starting
                ? 'Starting a new analysis…'
                : 'Analysis has not started.'}
          </p>
          <button
            type="button"
            onClick={restart}
            disabled={starting}
            className="mt-4 rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
          >
            {starting ? 'Starting…' : 'Run analysis'}
          </button>
        </div>
      )}

      {job?.warnings?.length ? (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {job.warnings.map((warning) => (
            <p key={warning}>{warning}</p>
          ))}
        </div>
      ) : null}

      {job?.errors?.length || error ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-[var(--danger)]">
          {error ? <p>{error}</p> : null}
          {job?.errors?.map((item) => (
            <p key={item}>{item}</p>
          ))}
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={restart}
              disabled={starting}
              className="rounded-lg border border-red-300 px-3 py-1.5 font-semibold disabled:opacity-50"
            >
              {starting ? 'Starting…' : 'Run analysis again'}
            </button>
            <Link to="/upload" className="rounded-lg border border-red-300 px-3 py-1.5 font-semibold">
              Re-upload file
            </Link>
          </div>
        </div>
      ) : null}

      {job?.status === 'completed' ? (
        <Link to="/results" className="inline-block text-[var(--accent)] underline">
          Open results
        </Link>
      ) : null}
    </main>
  )
}
