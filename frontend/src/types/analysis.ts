export type StageProgress = {
  name: string
  status: string
  duration_seconds?: number | null
}

export type AnalysisJob = {
  job_id: string
  file_id: string
  status: 'queued' | 'running' | 'completed' | 'failed'
  current_stage?: string | null
  stages: StageProgress[]
  errors: string[]
  warnings: string[]
  result?: AnalysisResult | null
  created_at: string
  updated_at: string
  tracing?: {
    enabled?: boolean
    project?: string
    has_api_key?: boolean
  }
}

export type InsightItem = {
  id: string
  category: string
  severity: string
  title: string
  statement: string
  evidence: string
  confidence: string
  related_columns?: string[]
}

export type AnalysisResult = {
  file_id: string
  active_file_id?: string
  profile?: {
    rows?: number
    columns?: number
    column_names?: string[]
    duplicate_rows?: number
    total_missing_pct?: number
    summary?: Record<string, unknown>
  }
  cleaning?: {
    cleaned_file_id?: string
    change_summary?: Record<string, unknown>
  }
  execution?: {
    success?: boolean
    output_files?: string[]
    charts?: Array<{
      chart_id: string
      title: string
      success: boolean
      output_files: string[]
    }>
  }
  insights?: {
    insights?: InsightItem[]
    anomalies?: InsightItem[]
    limitations?: string[]
    generator?: string
    summary?: {
      headline?: string
      exec_bullets?: string[]
      outcome?: string
      measure?: string
      insight_count?: number
      anomaly_count?: number
    }
  }
  supervisor?: {
    focus?: string
    outcome_column?: string | null
    measure_column?: string | null
    rationale?: string
    next_actions?: string[]
    run_cleaning?: boolean
    run_outliers?: boolean
    run_charts?: boolean
    max_charts?: number
    generator?: string
  }
  outliers?: {
    summary?: Record<string, unknown>
    columns?: Array<{
      column: string
      outlier_count: number
      outlier_pct: number
      expected_range: string
      top_values?: number[]
      statement: string
    }>
  }
  feature_relationships?: {
    top_numeric_correlations?: Array<Record<string, unknown>>
    mutual_information?: Array<{ feature: string; target: string; score: number }>
  }
  report?: {
    title?: string
    sections?: Array<{ id: string; title: string; content_markdown: string }>
    artifacts?: Array<{ format: string; path: string; size_bytes: number }>
  }
  visualization_plan?: {
    charts?: Array<{
      chart_id: string
      chart_type: string
      title: string
      rationale: string
    }>
  }
}

export type UploadMetadata = {
  file_id: string
  filename: string
  rows: number
  columns: string[]
  encoding: string | null
  content_type: string
  size_bytes: number
  stored_path: string
}
