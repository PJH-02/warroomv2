import { useEffect, useId, useMemo, useRef, useState } from 'react'
import type { ResearchChart } from '../contracts/research'
import { buildResearchChart } from '../viewModels/researchViewModel'

const COLORS = ['#7dd3fc', '#fbbf24', '#a7f3d0', '#fda4af', '#c4b5fd']

export function ReportChart({ chart }: { chart: ResearchChart }) {
  const container = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(640)
  const titleId = useId()
  const clipId = useId().replace(/:/g, '')
  useEffect(() => {
    if (!container.current) return
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(container.current)
    return () => observer.disconnect()
  }, [])
  const model = useMemo(() => buildResearchChart(chart, width), [chart, width])
  return (
    <figure className="research-chart" aria-labelledby={titleId}>
      <figcaption id={titleId}><strong>{chart.title}</strong><span>{chart.y_label} · {chart.unit}</span></figcaption>
      <div ref={container} className="research-chart-canvas">
        {model.empty ? <p className="empty-state">표시할 수 있는 관측값이 없습니다.</p> : chart.chart_type !== 'table' ? (
          <svg viewBox={`0 0 ${model.width} ${model.height}`} role="img" aria-labelledby={titleId}>
            <defs><clipPath id={clipId}><rect width={model.plotWidth} height={model.plotHeight} /></clipPath></defs>
            <g transform={`translate(${model.margin.left},${model.margin.top})`}>
              {model.yTicks.map((tick) => <g key={tick.value} transform={`translate(0,${tick.y})`}><line x2={model.plotWidth} stroke="#334155" /><text x={-10} dy=".35em" textAnchor="end">{tick.label}</text></g>)}
              {model.xTicks.map((tick) => <text key={tick.label} x={tick.x} y={model.plotHeight + 22} textAnchor="middle">{tick.label}</text>)}
              {chart.zero_line ? <line x2={model.plotWidth} y1={model.zeroY} y2={model.zeroY} stroke="#cbd5e1" strokeDasharray="4 3" /> : null}
              <g clipPath={`url(#${clipId})`}>
                {model.releaseMarkers.map((marker, index) => <line key={`${marker.label}-${index}`} x1={marker.position} x2={marker.position} y2={model.plotHeight} stroke="#94a3b8" strokeDasharray="2 4"><title>{marker.label} · {marker.date}</title></line>)}
                {model.series.map((series, index) => <g key={`${series.name}-${index}`} fill={COLORS[index % COLORS.length]}>
                  {chart.chart_type === 'line' ? <path d={series.path ?? undefined} fill="none" stroke={COLORS[index % COLORS.length]} strokeWidth={2} /> : null}
                  {series.points.map((point, pointIndex) => chart.chart_type === 'bar'
                    ? <rect key={pointIndex} x={point.x - model.barWidth * model.series.length / 2 + index * model.barWidth} y={Math.min(point.y, model.zeroY)} width={model.barWidth} height={Math.abs(model.zeroY - point.y)}><title>{series.name} · {point.label}: {point.value} {chart.unit}</title></rect>
                    : <circle key={pointIndex} cx={point.x} cy={point.y} r={chart.chart_type === 'scatter' ? 4 : 2.5}><title>{series.name} · {point.label}: {point.value} {chart.unit}</title></circle>)}
                </g>)}
              </g>
              <text x={model.plotWidth / 2} y={model.plotHeight + 48} textAnchor="middle">{chart.x_label}</text>
            </g>
          </svg>
        ) : null}
      </div>
      <div className="research-chart-legend">{chart.series.map((series, index) => <span key={`${series.name}-${index}`}><i style={{ background: COLORS[index % COLORS.length] }} />{series.name}</span>)}</div>
      <p className="research-meta">자료 기준 {chart.as_of ?? '미확인'} · 출처 {chart.source_ids.join(', ')}{model.missingCount > 0 ? ` · 결측 ${model.missingCount}개 (선 연결 제외)` : ''}</p>
      <details open={chart.chart_type === 'table'}><summary>차트 수치와 결측 확인</summary><div className="research-table-wrap"><table><thead><tr><th>계열</th><th>{chart.x_label}</th><th>{chart.unit}</th><th>상태</th></tr></thead><tbody>{chart.series.flatMap((series, index) => series.points.map((point, pointIndex) => <tr key={`${index}-${pointIndex}`}><td>{series.name}</td><td>{point.x}</td><td>{point.value ?? '미확인'}</td><td>{point.status}</td></tr>))}</tbody></table></div></details>
    </figure>
  )
}
