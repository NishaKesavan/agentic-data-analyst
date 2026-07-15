import { Link } from 'react-router-dom'
import { useSession } from '../state/session'

export function DashboardPage() {
  const { upload, job } = useSession()

  return (
    <main className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
      <section className="animate-rise overflow-hidden rounded-3xl border border-[var(--line)] bg-[var(--panel)] p-8 shadow-sm backdrop-blur sm:p-12">
        <p className="text-sm font-semibold uppercase tracking-[0.18em] text-[var(--accent)]">
          Agentic Data Analyst
        </p>
        <h1 className="display mt-3 max-w-3xl text-4xl font-semibold leading-tight text-[var(--ink)] sm:text-5xl">
          Turn raw tables into clear business insight.
        </h1>
        <p className="mt-4 max-w-2xl text-lg text-[var(--muted)]">
          Upload a CSV or Excel file. The LangGraph pipeline inspects, cleans, analyzes, charts, and
          writes a downloadable report — with retries when visualization code fails.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <Link
            to="/upload"
            className="rounded-lg bg-[var(--accent)] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-800"
          >
            Start with upload
          </Link>
          <Link
            to="/analysis"
            className="rounded-lg border border-[var(--line)] bg-white/80 px-5 py-2.5 text-sm font-semibold text-[var(--ink)] transition hover:border-[var(--accent)]"
          >
            View progress
          </Link>
        </div>
      </section>

      <section className="mt-8 grid gap-4 md:grid-cols-3">
        {[
          {
            title: 'Upload',
            body: upload
              ? `${upload.filename} · ${upload.rows} rows`
              : 'Bring CSV/Excel into the workspace.',
          },
          {
            title: 'Pipeline',
            body: job
              ? `${job.status} · ${job.current_stage ?? 'queued'}`
              : 'LangGraph orchestrates inspect → report.',
          },
          {
            title: 'Delivery',
            body: 'Charts, insights, and Markdown/HTML/PDF reports.',
          },
        ].map((card) => (
          <div
            key={card.title}
            className="animate-rise rounded-2xl border border-[var(--line)] bg-white/55 p-5 backdrop-blur"
          >
            <h2 className="display text-xl font-semibold">{card.title}</h2>
            <p className="mt-2 text-sm text-[var(--muted)]">{card.body}</p>
          </div>
        ))}
      </section>
    </main>
  )
}
