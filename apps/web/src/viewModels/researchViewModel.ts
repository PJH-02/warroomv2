import { extent, line, scaleLinear, scalePoint, scaleUtc } from 'd3'
import type { ResearchChart, ResearchPoint, ResearchReportSummary, ResearchSource } from '../contracts/research.js'

export function orderedResearchFeed(reports: ResearchReportSummary[]): ResearchReportSummary[] {
  return [...reports].sort((a, b) => (b.published_at ?? '').localeCompare(a.published_at ?? '') || b.version - a.version || a.report_id.localeCompare(b.report_id))
}

export function selectedResearchReport(reports: ResearchReportSummary[], selected: string | null): string | null {
  return reports.some((item) => item.report_id === selected) ? selected : orderedResearchFeed(reports)[0]?.report_id ?? null
}

export function researchStatusLabel(status: string): string {
  return ({ published: '게시됨', complete: '완료', partial: '부분 결과', corrected: '정정', pending: '분석 대기', queued: '분석 대기', running: '분석 중', failed: '실패' } as Record<string, string>)[status] ?? status
}

export function researchSourceUrl(source: ResearchSource): string | null {
  const candidate = source.url ?? source.source_url
  if (!candidate) return null
  try {
    const url = new URL(candidate)
    return ['http:', 'https:'].includes(url.protocol) ? url.href : null
  } catch { return null }
}

export function canExportResearchData(sourceIds: string[], sources: ResearchSource[]): boolean {
  return sourceIds.length > 0 && sourceIds.every((id) => {
    const matches = sources.filter((source) => source.source_id === id)
    return matches.length > 0 && matches.every((source) => source.export_allowed === true)
  })
}

export function chartValue(point: ResearchPoint): number | null {
  if (point.value === null || String(point.value).trim() === '') return null
  const value = Number(point.value)
  return Number.isFinite(value) ? value : null
}

const dateLike = (value: string | number) => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}(?:T.*)?$/.test(value) && Number.isFinite(Date.parse(value))
const numberLabel = (value: number) => new Intl.NumberFormat('en-US', { maximumFractionDigits: 3, notation: Math.abs(value) >= 1e7 ? 'compact' : 'standard' }).format(value)

export function buildResearchChart(chart: ResearchChart, containerWidth: number) {
  const width = Math.max(260, Number.isFinite(containerWidth) ? containerWidth : 640)
  const height = 300
  const margin = { left: 64, right: 22, top: 26, bottom: 62 }
  const plotWidth = width - margin.left - margin.right
  const plotHeight = height - margin.top - margin.bottom
  const points = chart.series.flatMap((series) => series.points)
  const values = points.map(chartValue).filter((value): value is number => value !== null)
  const domain = extent(values) as [number | undefined, number | undefined]
  let low = domain[0] ?? 0
  let high = domain[1] ?? 1
  if (chart.zero_line || chart.chart_type === 'bar') { low = Math.min(0, low); high = Math.max(0, high) }
  if (low === high) { const pad = Math.abs(low) * .05 || 1; low -= pad; high += pad }
  const yScale = scaleLinear().domain([low, high]).nice(5).range([plotHeight, 0])
  const timeAxis = points.length > 0 && points.every((point) => dateLike(point.x))
  const numericAxis = points.length > 0 && points.every((point) => typeof point.x === 'number' && Number.isFinite(point.x))
  const labels = [...new Set(points.map((point) => String(point.x)))]
  const pointScale = scalePoint().domain(labels).range([0, plotWidth]).padding(.5)
  const numericValues = points.map((point) => timeAxis ? Date.parse(String(point.x)) : Number(point.x))
  const xExtent = extent(numericValues) as [number | undefined, number | undefined]
  const minX = xExtent[0] ?? 0
  const maxX = xExtent[1] ?? 1
  const xScale = scaleLinear().domain(minX === maxX ? [minX - 1, maxX + 1] : [minX, maxX]).range([0, plotWidth])
  const x = (value: string | number) => timeAxis ? xScale(Date.parse(String(value))) : numericAxis ? xScale(Number(value)) : pointScale(String(value)) ?? Number.NaN
  const tickCount = Math.max(2, Math.floor(plotWidth / 105))
  const xTicks = timeAxis
    ? scaleUtc().domain([new Date(minX), new Date(maxX)]).ticks(tickCount).map((date) => ({ x: x(date.toISOString()), label: date.toISOString().slice(0, 10) }))
    : numericAxis
      ? xScale.ticks(tickCount).map((value) => ({ x: x(value), label: numberLabel(value) }))
      : labels.filter((_, index) => index % Math.max(1, Math.ceil(labels.length / tickCount)) === 0).map((label) => ({ x: x(label), label }))
  const path = line<ResearchPoint>().defined((point) => chartValue(point) !== null).x((point) => x(point.x)).y((point) => yScale(chartValue(point)!))
  const series = chart.series.map((series) => ({
    name: series.name,
    path: path(series.points),
    points: series.points.flatMap((point) => {
      const value = chartValue(point)
      return value === null ? [] : [{ x: x(point.x), y: yScale(value), value, label: String(point.x), status: point.status }]
    }),
  }))
  return {
    width, height, margin, plotWidth, plotHeight, series, xTicks,
    yTicks: yScale.ticks(5).map((value) => ({ y: yScale(value), label: numberLabel(value), value })),
    yDomain: yScale.domain(), zeroY: yScale(0), empty: values.length === 0,
    missingCount: points.length - values.length,
    barWidth: Math.min(32, plotWidth / Math.max(1, labels.length) * .7 / Math.max(1, series.length)),
    releaseMarkers: chart.release_markers.flatMap((marker) => {
      const position = x(marker.date)
      return Number.isFinite(position) && position >= 0 && position <= plotWidth ? [{ ...marker, position }] : []
    }),
  }
}
