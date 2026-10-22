import { useEffect, useState } from 'react'
import { createWarRoomApiClient } from '../api/client'
import type { ResearchChart, ResearchReport, ResearchReportSummary, ResearchSource, ResearchStatus } from '../contracts/research'
import { canExportResearchData, orderedResearchFeed, researchSourceUrl, researchStatusLabel, selectedResearchReport } from '../viewModels/researchViewModel'
import { ReportChart } from './ReportChart'

type Client = ReturnType<typeof createWarRoomApiClient>
type Detail = { report: ResearchReport; charts: ResearchChart[]; sources: ResearchSource[] }
const POLL_MS = 15000
const errorText = (error: unknown) => error instanceof Error ? error.message : '자료를 불러오지 못했습니다.'
const displayTime = (value: string | null | undefined) => value && Number.isFinite(Date.parse(value)) ? new Date(value).toLocaleString('ko-KR') : '미확인'

export function ResearchReportPanel({ client }: { client: Client }) {
  const [feed, setFeed] = useState<ResearchReportSummary[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const [status, setStatus] = useState<ResearchStatus | null>(null)
  const [detail, setDetail] = useState<Detail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [statusError, setStatusError] = useState<string | null>(null)
  const [updatedAt, setUpdatedAt] = useState<string | null>(null)
  const [refresh, setRefresh] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(12000)])
      const [reportsResult, statusResult] = await Promise.allSettled([client.listResearchReports(signal), client.fetchResearchStatus(signal)])
      if (controller.signal.aborted) return
      if (reportsResult.status === 'fulfilled') {
        const reports = orderedResearchFeed(reportsResult.value)
        setFeed(reports)
        setSelected((current) => selectedResearchReport(reports, current))
        setError(null)
        setUpdatedAt(new Date().toISOString())
      } else setError(errorText(reportsResult.reason))
      if (statusResult.status === 'fulfilled') { setStatus(statusResult.value); setStatusError(null) }
      else setStatusError(errorText(statusResult.reason))
      setLoading(false)
      timer = setTimeout(() => void poll(), POLL_MS)
    }
    void poll()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [client, refresh])

  useEffect(() => {
    const controller = new AbortController()
    setDetail(null)
    setDetailError(null)
    if (!selected) return () => controller.abort()
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(12000)])
    void Promise.all([client.fetchResearchReport(selected, signal), client.fetchResearchCharts(selected, signal), client.fetchResearchSources(selected, signal)])
      .then(([report, charts, sources]) => {
        if (controller.signal.aborted) return
        if (report.report_id !== selected || report.chart_ids.some((id) => !charts.some((chart) => chart.chart_id === id)) || charts.some((chart) => !report.chart_ids.includes(chart.chart_id))) throw new Error('리포트와 차트의 참조가 일치하지 않습니다.')
        setDetail({ report, charts, sources })
      }).catch((reason: unknown) => { if (!controller.signal.aborted) setDetailError(errorText(reason)) })
    return () => controller.abort()
  }, [client, selected, refresh])

  function exportData() {
    if (!detail || !canExportResearchData(detail.report.source_ids, detail.sources)) return
    const blob = new Blob([JSON.stringify(detail, null, 2)], { type: 'application/json;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `research-${detail.report.report_id.replace(/[^a-zA-Z0-9_-]/g, '_')}-v${detail.report.version}.json`
    anchor.click()
    setTimeout(() => URL.revokeObjectURL(url), 0)
  }

  return <section className="research-workspace" aria-label="자동 연구 리포트">
    <header className="panel research-heading"><div><p className="eyebrow">Research reports</p><h2>데이터에서 확인한 변화</h2><p>발표와 시장 변동을 계산으로 분석한 리포트입니다. 15초마다 갱신합니다.</p></div><button type="button" className="secondary-action" onClick={() => setRefresh((value) => value + 1)}>새로고침</button></header>
    <div className="research-operation" aria-live="polite"><span>마지막 조회 {displayTime(updatedAt)}</span><span>대기 작업 {status?.queue_length ?? '미확인'}</span>{status?.worker_status ? <span>워커 {status.worker_status}</span> : null}{status?.heartbeat_at ? <span>Heartbeat {displayTime(status.heartbeat_at)}</span> : null}</div>
    {error ? <p role="alert" className="research-error">자동 갱신 실패 · {error}{feed.length ? ' · 마지막으로 받은 자료를 표시합니다.' : ''}</p> : null}
    {statusError ? <p className="research-meta">운영 상태 조회 실패 · {statusError}</p> : null}
    <div className="research-layout">
      <aside className="panel research-feed" aria-label="리포트 목록"><h3>리포트</h3>{loading ? <p aria-live="polite">목록을 불러오는 중입니다.</p> : feed.length === 0 ? <p className="empty-state">아직 게시된 리포트가 없습니다. 신호 수집과 분석 상태를 확인하세요.</p> : <ol>{feed.map((report) => <li key={report.report_id}><button type="button" onClick={() => setSelected(report.report_id)} aria-current={selected === report.report_id ? 'true' : undefined}><span className="research-meta">v{report.version} · {researchStatusLabel(report.status)}</span><strong>{report.title}</strong><span>{report.summary}</span><time dateTime={report.published_at ?? undefined}>{displayTime(report.published_at)}</time></button></li>)}</ol>}</aside>
      <article className="panel research-detail" aria-busy={Boolean(selected && !detail && !detailError)}>
        {detailError ? <p role="alert" className="research-error">상세 조회 실패 · {detailError}</p> : !detail ? <p className="empty-state">{selected ? '리포트와 근거를 불러오는 중입니다.' : '리포트가 게시되면 상세 내용이 표시됩니다.'}</p> : <>
          <div className="research-detail-top"><p className="eyebrow">{researchStatusLabel(detail.report.status)} · v{detail.report.version}</p><button type="button" className="secondary-action" onClick={exportData} disabled={!canExportResearchData(detail.report.source_ids, detail.sources)} title="모든 출처의 자료 내보내기가 허용된 경우 이용할 수 있습니다.">JSON 내보내기</button></div>
          <h2>{detail.report.title}</h2><p className="research-lead">{detail.report.summary}</p>
          <dl className="research-dates"><div><dt>데이터 기준시각</dt><dd>{displayTime(detail.report.data_as_of)}</dd></div><div><dt>게시시각</dt><dd>{displayTime(detail.report.published_at)}</dd></div></dl>
          {detail.report.corrected_from ? <p className="research-notice">정정 보고서 · 이전 버전 <button type="button" onClick={() => setSelected(detail.report.corrected_from)}>{detail.report.corrected_from}</button></p> : null}
          {detail.report.partial_reasons.length ? <div className="research-notice"><strong>분석하지 못한 항목</strong><ul>{detail.report.partial_reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul></div> : null}
          {detail.report.sections.map((section, index) => <section className="research-section" key={`${section.title}-${index}`}><h3>{section.title}</h3><p>{section.body}</p></section>)}
          {detail.charts.map((chart) => <ReportChart key={chart.chart_id} chart={chart} />)}
          <section className="research-sources"><h3>출처와 원문</h3>{detail.sources.length === 0 ? <p className="empty-state">출처 정보가 없습니다.</p> : detail.sources.map((source, index) => {
            const url = researchSourceUrl(source)
            return <details key={`${source.source_record_id ?? source.source_id}-${index}`}><summary>{source.title ?? source.source_id}</summary><dl><div><dt>출처</dt><dd>{source.source_id}</dd></div><div><dt>발표시각</dt><dd>{displayTime(source.published_at)}</dd></div><div><dt>수집시각</dt><dd>{displayTime(source.retrieved_at)}</dd></div>{source.raw_hash ? <div><dt>원문 식별값</dt><dd><code>{source.raw_hash}</code></dd></div> : null}</dl>{url ? <a href={url} target="_blank" rel="noopener noreferrer">공식 원문 열기</a> : <p>원문 링크를 사용할 수 없습니다.</p>}</details>
          })}</section>
        </>}
      </article>
    </div>
    {status?.sources?.length ? <details className="panel research-source-status"><summary>자료 수집 상태</summary><ul>{status.sources.map((source) => <li key={source.source_id}><strong>{source.source_id}</strong> · {source.status}{source.reason ? ` · ${source.reason}` : ''}{source.last_success_at ? ` · 최근 성공 ${displayTime(source.last_success_at)}` : ''}</li>)}</ul></details> : null}
  </section>
}
