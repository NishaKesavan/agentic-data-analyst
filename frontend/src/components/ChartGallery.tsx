import { basename, figureUrl } from '../api/client'
import type { AnalysisResult } from '../types/analysis'

function pickPreviewFile(outputFiles: string[] | undefined): { file: string; kind: 'png' | 'html' } | null {
  if (!outputFiles?.length) return null
  const names = outputFiles.map((path) => basename(path))
  const png = names.find((name) => name.toLowerCase().endsWith('.png'))
  if (png) return { file: png, kind: 'png' }
  const html = names.find((name) => name.toLowerCase().endsWith('.html'))
  if (html) return { file: html, kind: 'html' }
  return { file: names[0], kind: names[0].toLowerCase().endsWith('.png') ? 'png' : 'html' }
}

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
      <div>
        <h2 className="display text-2xl font-semibold">Charts</h2>
        <p className="mt-1 text-sm text-[var(--muted)]">
          Inline previews only — charts are not downloaded separately. Use the report (HTML/PDF)
          below for one file that includes every diagram.
        </p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        {charts.map((chart) => {
          const picked = pickPreviewFile(chart.output_files)
          const src = picked ? figureUrl(activeFileId, picked.file) : null
          return (
            <article
              key={chart.chart_id}
              className="overflow-hidden rounded-2xl border border-[var(--line)] bg-[var(--panel)] shadow-sm backdrop-blur"
            >
              <div className="border-b border-[var(--line)] px-4 py-3">
                <h3 className="font-semibold">{chart.title}</h3>
                <p className="text-xs text-[var(--muted)]">{chart.success ? 'Preview' : 'Failed'}</p>
              </div>
              {src && chart.success ? (
                picked?.kind === 'png' ? (
                  <img
                    src={src}
                    alt={chart.title}
                    className="max-h-[360px] w-full bg-white object-contain"
                    loading="lazy"
                  />
                ) : (
                  <iframe title={chart.title} src={src} className="h-[360px] w-full bg-white" />
                )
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
