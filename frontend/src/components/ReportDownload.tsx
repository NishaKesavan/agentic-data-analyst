import { reportDownloadUrl } from '../api/client'

const formats: Array<'html' | 'pdf' | 'markdown'> = ['html', 'pdf', 'markdown']

export function ReportDownload({ fileId, title }: { fileId: string; title?: string }) {
  return (
    <div className="animate-rise rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-6 backdrop-blur">
      <h2 className="display text-2xl font-semibold">Download report</h2>
      <p className="mt-1 text-sm text-[var(--muted)]">
        {title ?? 'One file with narrative + embedded charts (HTML/PDF).'}
      </p>
      <div className="mt-5 flex flex-wrap gap-3">
        {formats.map((format) => (
          <a
            key={format}
            href={reportDownloadUrl(fileId, format)}
            className="rounded-lg border border-[var(--line)] bg-white px-4 py-2 text-sm font-semibold text-[var(--ink)] transition hover:border-[var(--accent)] hover:text-[var(--accent)]"
          >
            {format.toUpperCase()}
          </a>
        ))}
      </div>
    </div>
  )
}
