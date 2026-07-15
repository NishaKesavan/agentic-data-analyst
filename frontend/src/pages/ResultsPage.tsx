import { Link } from 'react-router-dom'
import { ChartGallery } from '../components/ChartGallery'
import { InsightsList } from '../components/InsightsList'
import { ReportDownload } from '../components/ReportDownload'
import { useSession } from '../state/session'

export function ResultsPage() {
  const { upload, job } = useSession()
  const result = job?.result
  const activeFileId = result?.active_file_id || result?.file_id || upload?.file_id

  if (!job || job.status !== 'completed' || !result || !activeFileId) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
        <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-6 backdrop-blur">
          <h1 className="display text-2xl font-semibold">Results not ready</h1>
          <p className="mt-2 text-[var(--muted)]">
            Complete an analysis run to view charts, insights, and report downloads.
          </p>
          <Link to="/analysis" className="mt-4 inline-block text-[var(--accent)] underline">
            Check progress
          </Link>
        </div>
      </main>
    )
  }

  const bullets =
    result.insights?.summary?.exec_bullets?.length
      ? result.insights.summary.exec_bullets
      : result.insights?.insights?.[0]?.statement
        ? [result.insights.insights[0].statement]
        : []
  const headline = result.insights?.summary?.headline || bullets[0]
  const recommendations =
    result.insights?.insights?.filter((item) => item.category === 'recommendation').slice(0, 3) ?? []

  return (
    <main className="mx-auto max-w-6xl space-y-8 px-4 py-10 sm:px-6">
      <section className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-6 backdrop-blur">
        <h1 className="display text-3xl font-semibold">Analysis results</h1>
        <p className="mt-2 text-[var(--muted)]">
          {result.profile?.rows ?? '—'} rows · {result.profile?.columns ?? '—'} columns · missing{' '}
          {result.profile?.total_missing_pct ?? 0}%
          {result.insights?.summary?.outcome
            ? ` · outcome: ${result.insights.summary.outcome}`
            : result.insights?.summary?.measure
              ? ` · measure: ${result.insights.summary.measure}`
              : ''}
          {result.supervisor?.focus ? ` · supervisor focus: ${result.supervisor.focus}` : ''}
        </p>
        {result.supervisor?.rationale ? (
          <p className="mt-3 text-sm text-[var(--muted)]">{result.supervisor.rationale}</p>
        ) : null}
      </section>

      {headline ? (
        <section className="animate-rise rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-6 backdrop-blur">
          <h2 className="display text-2xl font-semibold">Executive summary</h2>
          <p className="mt-3 text-[var(--ink)]">{headline}</p>
          {bullets.length > 1 ? (
            <ul className="mt-4 list-disc space-y-2 pl-5 text-sm text-[var(--muted)]">
              {bullets.slice(1).map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          ) : null}
          {recommendations.length ? (
            <div className="mt-5 border-t border-[var(--line)] pt-4">
              <p className="text-sm font-semibold text-[var(--ink)]">Suggested actions</p>
              <ul className="mt-2 space-y-2 text-sm text-[var(--muted)]">
                {recommendations.map((item) => (
                  <li key={item.id}>
                    <span className="font-medium text-[var(--ink)]">{item.title}:</span> {item.statement}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </section>
      ) : null}

      <ChartGallery result={result} activeFileId={activeFileId} />
      {result.outliers?.columns?.length ? (
        <section className="animate-rise rounded-2xl border border-amber-200 bg-amber-50/70 p-6">
          <h2 className="display text-2xl font-semibold">Anomaly detection</h2>
          <p className="mt-1 text-sm text-[var(--muted)]">
            IQR-based outlier scan on measure columns (identifiers excluded).
          </p>
          <ul className="mt-4 space-y-2">
            {result.outliers.columns.slice(0, 5).map((item) => (
              <li key={item.column} className="rounded-lg border border-amber-200 bg-white/80 px-3 py-2 text-sm">
                <strong>{item.column}</strong> — {item.statement}
                {item.top_values?.length ? (
                  <span className="mt-1 block text-[var(--muted)]">
                    Top values: {item.top_values.slice(0, 3).join(', ')} · expected ~{item.expected_range}
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <InsightsList
        insights={result.insights?.insights}
        anomalies={result.insights?.anomalies}
        limitations={result.insights?.limitations}
      />
      <ReportDownload fileId={activeFileId} title={result.report?.title} />
    </main>
  )
}
