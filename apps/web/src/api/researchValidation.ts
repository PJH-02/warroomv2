import type { ResearchChart, ResearchReport, ResearchReportSummary, ResearchSource, ResearchStatus } from '../contracts/research.js'

function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('Invalid research API object')
  return value as Record<string, unknown>
}
function string(value: unknown): asserts value is string {
  if (typeof value !== 'string') throw new Error('Invalid research API text')
}
function optionalTime(value: unknown): void {
  if (value !== null && value !== undefined) string(value)
}
function strings(value: unknown): void {
  if (!Array.isArray(value)) throw new Error('Invalid research API reference list')
  value.forEach(string)
}
function list<T>(value: unknown, validate: (item: unknown) => T): T[] {
  if (!Array.isArray(value)) throw new Error('Invalid research API list')
  return value.map(validate)
}

export function parseResearchSummary(value: unknown): ResearchReportSummary {
  const item = record(value)
  for (const key of ['report_id', 'issue_id', 'status', 'title', 'summary']) string(item[key])
  if (!Number.isInteger(item.version) || Number(item.version) < 1) throw new Error('Invalid research report version')
  for (const key of ['data_as_of', 'published_at', 'corrected_from']) optionalTime(item[key])
  for (const key of ['source_ids', 'chart_ids', 'partial_reasons']) strings(item[key])
  return item as unknown as ResearchReportSummary
}
export const parseResearchFeed = (value: unknown): ResearchReportSummary[] => list(value, parseResearchSummary)

export function parseResearchReport(value: unknown): ResearchReport {
  parseResearchSummary(value)
  const item = record(value)
  list(item.sections, (section) => {
    const block = record(section)
    string(block.title)
    string(block.body)
    for (const key of ['finding_ids', 'metric_ids', 'chart_ids']) if (block[key] !== undefined) strings(block[key])
    return block
  })
  return item as unknown as ResearchReport
}

export function parseResearchCharts(value: unknown): ResearchChart[] {
  return list(value, (chart) => {
    const item = record(chart)
    for (const key of ['chart_id', 'title', 'x_label', 'y_label', 'unit']) string(item[key])
    if (!['line', 'bar', 'scatter', 'table'].includes(String(item.chart_type))) throw new Error('Unsupported research chart type')
    if (typeof item.zero_line !== 'boolean') throw new Error('Invalid research chart zero line')
    optionalTime(item.as_of)
    strings(item.source_ids)
    strings(item.metric_ids)
    list(item.series, (series) => {
      const line = record(series)
      string(line.name)
      string(line.metric_id)
      list(line.points, (point) => {
        const p = record(point)
        if (typeof p.x !== 'string' && typeof p.x !== 'number') throw new Error('Invalid chart x value')
        string(p.status)
        if (p.value !== null && (typeof p.value !== 'string' && typeof p.value !== 'number' || String(p.value).trim() === '' || !Number.isFinite(Number(p.value)))) throw new Error('Invalid chart value')
        return p
      })
      return line
    })
    list(item.release_markers, (marker) => {
      const m = record(marker)
      string(m.date)
      string(m.label)
      return m
    })
    const chartSeries = item.series as Record<string, unknown>[]
    if (chartSeries.length !== (item.metric_ids as string[]).length || chartSeries.some((series, index) => series.metric_id !== (item.metric_ids as string[])[index])) throw new Error('Chart series and metric references differ')
    return item as unknown as ResearchChart
  })
}

export function parseResearchSources(value: unknown): ResearchSource[] {
  return list(value, (source) => {
    const item = record(source)
    string(item.source_id)
    for (const key of ['title', 'url', 'source_url', 'raw_hash', 'source_record_id']) if (item[key] !== undefined) string(item[key])
    optionalTime(item.retrieved_at)
    optionalTime(item.published_at)
    if (item.export_allowed !== undefined && typeof item.export_allowed !== 'boolean') throw new Error('Invalid source export permission')
    return item as unknown as ResearchSource
  })
}

export function parseResearchStatus(value: unknown): ResearchStatus {
  const item = record(value)
  if (!Number.isInteger(item.queue_length) || Number(item.queue_length) < 0) throw new Error('Invalid research queue length')
  if (item.worker_status !== undefined) string(item.worker_status)
  optionalTime(item.heartbeat_at)
  if (item.sources !== undefined) list(item.sources, (source) => {
    const sourceItem = record(source)
    string(sourceItem.source_id)
    string(sourceItem.status)
    optionalTime(sourceItem.reason)
    optionalTime(sourceItem.last_success_at)
    return sourceItem
  })
  return item as unknown as ResearchStatus
}
