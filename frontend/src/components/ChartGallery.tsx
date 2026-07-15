import { basename, figureUrl } from '../api/client'
import type { AnalysisResult } from '../types/analysis'

export function ChartGallery({
  result,
  activeFileId,
}: {
  result?: AnalysisResult | null
  activeFileId: string
}) {
  const charts = result?.execution?.charts ?? []
  const plan = result?.visualization_plan?.charts ?? []

  if (!charts.length && !plan.length) {
    return (
      <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-6 text-[var(--muted)] backdrop-blur">
        No charts available yet.
      </div>
    )
  }

  return (
    <div className="animate-rise space-y-4">
      <h2 className="display text-2xl font-semibold">Charts</h2>
      <div className="grid gap-4 lg:grid-cols-2">
        {charts.map((chart) => {
          const file = chart.output_files?.[0]
          const name = file ? basename(file) : null
          const src = name ? figureUrl(activeFileId, name) : null
          return (
            <article
              key={chart.chart_id}
              className="overflow-hidden rounded-2xl border border-[var(--line)] bg-[var(--panel)] shadow-sm backdrop-blur"
            >
              <div className="border-b border-[var(--line)] px-4 py-3">
                <h3 className="font-semibold">{chart.title}</h3>
                <p className="text-xs text-[var(--muted)]">{chart.success ? 'Rendered' : 'Failed'}</p>
              </div>
              {src && chart.success ? (
                <iframe title={chart.title} src={src} className="h-[360px] w-full bg-white" />
              ) : (
                <div className="flex h-[180px] items-center justify-center text-sm text-[var(--muted)]">
                  Chart output unavailable
                </div>
              )}
            </article>
          )
        })}
      </div>

      {plan.length ? (
        <div className="rounded-2xl border border-[var(--line)] bg-white/50 p-4 text-sm text-[var(--muted)]">
          <p className="font-medium text-[var(--ink)]">Planner rationales</p>
          <ul className="mt-2 space-y-1">
            {plan.slice(0, 6).map((item) => (
              <li key={item.chart_id}>
                <span className="font-medium text-[var(--ink)]">{item.title}</span> — {item.rationale}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  )
}
