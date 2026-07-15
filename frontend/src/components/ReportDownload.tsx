import { reportDownloadUrl } from '../api/client'

const formats: Array<'html' | 'pdf'> = ['html', 'pdf']

export function ReportDownload({ fileId, title }: { fileId: string; title?: string }) {
  return (
    <div className="animate-rise rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-6 backdrop-blur">
      <h2 className="display text-2xl font-semibold">Download report</h2>
      <p className="mt-1 text-sm text-[var(--muted)]">
        {title
          ? `${title} — one file with insights and all charts embedded.`
          : 'One file with narrative and all charts embedded. Prefer PDF or HTML over separate plot files.'}
      </p>
      <div className="mt-5 flex flex-wrap gap-3">
        {formats.map((format) => (
          <a
            key={format}
            href={reportDownloadUrl(fileId, format)}
            download={`analysis-report.${format === 'html' ? 'html' : 'pdf'}`}
            className="rounded-lg border border-[var(--line)] bg-white px-4 py-2 text-sm font-semibold text-[var(--ink)] transition hover:border-[var(--accent)] hover:text-[var(--accent)]"
          >
            {format.toUpperCase()}
          </a>
        ))}
      </div>
    </div>
  )
}
