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

  return (
    <main className="mx-auto max-w-6xl space-y-8 px-4 py-10 sm:px-6">
      <section className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-6 backdrop-blur">
        <h1 className="display text-3xl font-semibold">Analysis results</h1>
        <p className="mt-2 text-[var(--muted)]">
          {result.profile?.rows ?? '—'} rows · {result.profile?.columns ?? '—'} columns · missing{' '}
          {result.profile?.total_missing_pct ?? 0}%
        </p>
      </section>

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
