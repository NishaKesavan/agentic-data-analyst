import type { InsightItem } from '../types/analysis'

function severityClass(severity: string) {
  if (severity === 'warning' || severity === 'anomaly') return 'border-amber-300 bg-amber-50'
  if (severity === 'positive') return 'border-emerald-300 bg-emerald-50'
  return 'border-slate-200 bg-white/70'
}

export function InsightsList({
  insights,
  anomalies,
  limitations,
}: {
  insights?: InsightItem[]
  anomalies?: InsightItem[]
  limitations?: string[]
}) {
  if (!insights?.length) {
    return (
      <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-6 text-[var(--muted)] backdrop-blur">
        No insights yet.
      </div>
    )
  }

  return (
    <div className="animate-rise space-y-4">
      <h2 className="display text-2xl font-semibold">Insights</h2>
      <div className="grid gap-3">
        {insights.map((item) => (
          <article
            key={item.id}
            className={`rounded-xl border px-4 py-3 ${severityClass(item.severity)}`}
          >
            <div className="flex flex-wrap items-center gap-2 text-xs uppercase tracking-wide text-[var(--muted)]">
              <span>{item.category}</span>
              <span>·</span>
              <span>{item.confidence} confidence</span>
            </div>
            <h3 className="mt-1 font-semibold text-[var(--ink)]">{item.title}</h3>
            <p className="mt-1 text-[var(--ink)]">{item.statement}</p>
            <p className="mt-2 text-sm text-[var(--muted)]">Evidence: {item.evidence}</p>
          </article>
        ))}
      </div>

      {anomalies?.length ? (
        <div>
          <h3 className="display text-lg font-semibold">Anomalies</h3>
          <ul className="mt-2 space-y-2">
            {anomalies.map((item) => (
              <li key={item.id} className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm">
                <strong>{item.title}</strong> — {item.statement}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {limitations?.length ? (
        <div className="rounded-xl border border-[var(--line)] bg-white/60 p-4 text-sm text-[var(--muted)]">
          <p className="font-medium text-[var(--ink)]">Limitations</p>
          <ul className="mt-2 list-disc space-y-1 pl-5">
            {limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  )
}
