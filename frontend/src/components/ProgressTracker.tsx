import type { StageProgress } from '../types/analysis'

const LABELS: Record<string, string> = {
  inspect: 'Inspect',
  supervisor: 'Supervisor',
  clean: 'Clean',
  eda: 'EDA',
  correlation: 'Correlation',
  outliers: 'Anomalies',
  visualization_plan: 'Viz plan',
  generate_code: 'Generate code',
  run_code: 'Run code',
  insights: 'Insights',
  report: 'Report',
}

function statusColor(status: string) {
  if (status === 'completed') return 'bg-[var(--ok)]'
  if (status === 'running') return 'bg-[var(--accent-2)] animate-pulse-bar'
  if (status === 'failed') return 'bg-[var(--danger)]'
  if (status === 'skipped') return 'bg-amber-500'
  return 'bg-slate-300'
}

export function ProgressTracker({
  stages,
  currentStage,
}: {
  stages: StageProgress[]
  currentStage?: string | null
}) {
  return (
    <div className="animate-rise rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-6 backdrop-blur">
      <div className="flex items-end justify-between gap-3">
        <div>
          <h2 className="display text-2xl font-semibold">Analysis progress</h2>
          <p className="mt-1 text-sm text-[var(--muted)]">
            Current stage: <span className="font-semibold text-[var(--ink)]">{currentStage ?? '—'}</span>
          </p>
        </div>
      </div>

      <ol className="mt-6 space-y-3">
        {stages.map((stage) => (
          <li key={stage.name} className="flex items-center gap-3">
            <span className={`h-2.5 w-2.5 rounded-full ${statusColor(stage.status)}`} />
            <div className="flex min-w-0 flex-1 items-center justify-between gap-3">
              <span className="truncate font-medium">{LABELS[stage.name] ?? stage.name}</span>
              <span className="text-xs uppercase tracking-wide text-[var(--muted)]">
                {stage.status}
                {typeof stage.duration_seconds === 'number' ? ` · ${stage.duration_seconds.toFixed(2)}s` : ''}
              </span>
            </div>
          </li>
        ))}
      </ol>
    </div>
  )
}
