import type { AnalysisJob, UploadMetadata } from '../types/analysis'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function parseError(response: Response): Promise<string> {
  try {
    const data = await response.json()
    if (typeof data?.detail === 'string') return data.detail
    if (Array.isArray(data?.detail)) {
      return data.detail.map((item: { msg?: string }) => item.msg ?? JSON.stringify(item)).join('; ')
    }
    return JSON.stringify(data)
  } catch {
    return response.statusText || 'Request failed'
  }
}

export async function uploadDataset(file: File): Promise<UploadMetadata> {
  const form = new FormData()
  form.append('file', file)
  const response = await fetch(`${API_BASE}/api/upload`, {
    method: 'POST',
    body: form,
  })
  if (!response.ok) throw new ApiError(response.status, await parseError(response))
  return response.json()
}

export async function startAnalysis(fileId: string): Promise<AnalysisJob> {
  const response = await fetch(`${API_BASE}/api/analysis/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      file_id: fileId,
      include_charts: true,
      max_viz_retries: 2,
      report_formats: ['markdown', 'html', 'pdf'],
    }),
  })
  if (!response.ok) throw new ApiError(response.status, await parseError(response))
  return response.json()
}

export async function getAnalysisJob(jobId: string): Promise<AnalysisJob> {
  const response = await fetch(`${API_BASE}/api/analysis/${jobId}`)
  if (!response.ok) throw new ApiError(response.status, await parseError(response))
  return response.json()
}

export function figureUrl(fileId: string, filename: string): string {
  return `${API_BASE}/api/datasets/${encodeURIComponent(fileId)}/figures/${encodeURIComponent(filename)}`
}

export function reportDownloadUrl(fileId: string, format: 'html' | 'pdf' | 'markdown'): string {
  return `${API_BASE}/api/datasets/${encodeURIComponent(fileId)}/report/download?format=${format}`
}

export function basename(path: string): string {
  const parts = path.replace(/\\/g, '/').split('/')
  return parts[parts.length - 1] || path
}
