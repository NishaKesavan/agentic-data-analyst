import { useSession } from '../state/session'

type Props = {
  file: File | null
  onFileChange: (file: File | null) => void
  onUpload: () => void
  uploading: boolean
  error: string | null
}

export function FileUpload({ file, onFileChange, onUpload, uploading, error }: Props) {
  return (
    <div className="animate-rise rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-6 shadow-sm backdrop-blur">
      <h2 className="display text-2xl font-semibold">Upload dataset</h2>
      <p className="mt-2 text-[var(--muted)]">CSV or Excel (.xlsx). Max size follows server config (default 50MB).</p>

      <label className="mt-6 flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white/60 px-6 py-10 transition hover:border-[var(--accent)] hover:bg-teal-50/40">
        <span className="display text-lg font-medium">Drop a file or browse</span>
        <span className="mt-1 text-sm text-[var(--muted)]">
          {file ? file.name : 'No file selected'}
        </span>
        <input
          type="file"
          accept=".csv,.xlsx,.xls,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          className="sr-only"
          onChange={(event) => onFileChange(event.target.files?.[0] ?? null)}
        />
      </label>

      {error ? (
        <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-[var(--danger)]">{error}</p>
      ) : null}

      <button
        type="button"
        disabled={!file || uploading}
        onClick={onUpload}
        className="mt-6 rounded-lg bg-[var(--accent)] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-800 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {uploading ? 'Uploading…' : 'Upload & continue'}
      </button>

      <SessionHint />
    </div>
  )
}

function SessionHint() {
  const { upload } = useSession()
  if (!upload) return null
  return (
    <p className="mt-4 text-sm text-[var(--muted)]">
      Last upload: <span className="font-medium text-[var(--ink)]">{upload.filename}</span> · {upload.rows} rows ·{' '}
      {upload.columns.length} columns
    </p>
  )
}
