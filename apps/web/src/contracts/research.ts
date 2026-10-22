export type ResearchReportSummary = {
  report_id: string
  issue_id: string
  version: number
  status: string
  title: string
  summary: string
  data_as_of: string | null
  published_at: string | null
  source_ids: string[]
  chart_ids: string[]
  partial_reasons: string[]
  corrected_from: string | null
}

export type ResearchSection = {
  kind?: string
  title: string
  body: string
  finding_ids?: string[]
  metric_ids?: string[]
  chart_ids?: string[]
}

export type ResearchReport = ResearchReportSummary & { sections: ResearchSection[] }
export type ResearchPoint = { x: string | number; value: string | number | null; status: string }
export type ResearchChart = {
  chart_id: string
  chart_type: 'line' | 'bar' | 'scatter' | 'table'
  title: string
  x_label: string
  y_label: string
  unit: string
  zero_line: boolean
  as_of: string | null
  source_ids: string[]
  metric_ids: string[]
  series: { name: string; metric_id: string; points: ResearchPoint[] }[]
  release_markers: { date: string; label: string }[]
}

export type ResearchSource = {
  source_id: string
  title?: string
  url?: string
  source_url?: string
  retrieved_at?: string | null
  published_at?: string | null
  raw_hash?: string
  source_record_id?: string
  export_allowed?: boolean
}

export type ResearchStatus = {
  queue_length: number
  worker_status?: string
  heartbeat_at?: string | null
  sources?: { source_id: string; status: string; reason?: string | null; last_success_at?: string | null }[]
}
