import type {
  FinalCallAnalystRunViewModel,
  FinalCallBriefViewModel,
  FinalCallModeMeta,
  FinalCallStageEntry,
  FinalCallSummaryBlock,
} from '../viewModels/reportViewModel'
import { CountryAnalystCard } from './CountryAnalystCard'
import { EvidenceCardList } from './EvidenceCardList'

export function FinalCallBriefPanel({ brief }: { brief: FinalCallBriefViewModel | null }) {
  return (
    <section className="panel final-call-panel" aria-labelledby="final-call-title">
      <div className="panel-heading final-call-heading">
        <div>
          <p className="eyebrow">House brief</p>
          <h2 id="final-call-title">하우스 최종 콜</h2>
        </div>
        {brief ? <ModePill mode={brief.provenanceDetails.generationMode} /> : null}
      </div>
      {brief ? (
        <div className="final-call-layout">
          <article className="wide-card report-hero-card final-call-card">
            <div className="final-call-card-header">
              <h3>토론 생성 종합 / Debate-generated synthesis</h3>
              <ModePill mode={brief.provenanceDetails.generationMode} compact />
            </div>
            <p>{brief.summaryBlocks.debate.body}</p>
            <SourceLine block={brief.summaryBlocks.debate} />
            {brief.finalCall !== brief.summaryBlocks.debate.body ? (
              <p className="final-call-secondary-copy">Legacy final_call: {brief.finalCall}</p>
            ) : null}
          </article>

          <SummaryCard block={brief.summaryBlocks.macro} />
          <SummaryCard block={brief.summaryBlocks.geopolitical} />

          <article>
            <h3>미국 시사점</h3>
            <p>{brief.usImplication}</p>
          </article>
          <article>
            <h3>한국 시사점</h3>
            <p>{brief.krImplication}</p>
          </article>

          <article className="wide-card">
            <h3>애널리스트 / 토론 실행 상태</h3>
            {brief.analystRunCards.length ? (
              <div className="analyst-run-grid">
                {brief.analystRunCards.map((run) => <AnalystRunCard key={run.id} run={run} />)}
              </div>
            ) : <p className="empty-state">final_call_brief.analyst_runs 또는 debate_trace 실행 정보가 아직 없습니다.</p>}
          </article>

          <article className="wide-card provenance-card">
            <div className="final-call-card-header">
              <h3>생성 출처 / Provenance</h3>
              <ModePill mode={brief.provenanceDetails.generationMode} compact />
            </div>
            <p className="mode-note">{brief.provenanceDetails.generationMode.description}</p>
            <p className="refs">{brief.provenanceDetails.note}</p>
            <ProvenanceDetails brief={brief} />
          </article>

          <article className="wide-card">
            <h3>상위 리스크 / 단서</h3>
            {brief.topRisks.length ? (
              <ul className="compact-list">{brief.topRisks.map((risk) => <li key={risk}>{risk}</li>)}</ul>
            ) : <p className="empty-state">리스크 검토 결과가 제한적입니다.</p>}
          </article>
          <article className="wide-card">
            <h3>연결 증거 카드</h3>
            <EvidenceCardList cards={brief.evidenceCards} fallbackRefs={brief.fallbackEvidenceRefs} />
          </article>
          <article className="wide-card">
            <h3>국가 애널리스트 상태</h3>
            <div className="country-analyst-grid">
              {brief.countryAnalysts.map((analyst) => <CountryAnalystCard key={String(analyst.country_code)} analyst={analyst} />)}
            </div>
          </article>
        </div>
      ) : <p className="empty-state">세션 실행 후 최종 콜 브리프가 표시됩니다.</p>}
    </section>
  )
}

function SummaryCard({ block }: { block: FinalCallSummaryBlock }) {
  return (
    <article className={block.isFallback ? 'summary-source-fallback' : undefined}>
      <h3>{block.title}</h3>
      <p>{block.body}</p>
      <SourceLine block={block} />
    </article>
  )
}

function SourceLine({ block }: { block: FinalCallSummaryBlock }) {
  return (
    <p className={block.isFallback ? 'fallback-note' : 'source-note'}>
      {block.sourceLabel}
    </p>
  )
}

function AnalystRunCard({ run }: { run: FinalCallAnalystRunViewModel }) {
  return (
    <div className="analyst-run-card">
      <div className="analyst-run-card-header">
        <span className="role-label">{run.role}</span>
        <span className="phase-label">{run.phase}</span>
      </div>
      <div className="mode-row">
        <span className="status-pill">{run.status}</span>
        <ModePill mode={run.mode} compact />
      </div>
      <p>{run.summary}</p>
      <dl className="provenance-mini-grid">
        <div>
          <dt>Provider</dt>
          <dd>{run.provider}</dd>
        </div>
        <div>
          <dt>Model</dt>
          <dd>{run.model}</dd>
        </div>
      </dl>
      <InlineRefs label="Evidence refs" values={run.evidenceRefs} />
      <InlineRefs label="Message IDs" values={run.messageIds} />
      <InlineRefs label="Source IDs" values={run.sourceIds} />
    </div>
  )
}

function ProvenanceDetails({ brief }: { brief: FinalCallBriefViewModel }) {
  const provenance = brief.provenanceDetails
  return (
    <div className="provenance-stack">
      <InlineRefs label="Source IDs" values={provenance.sourceIds} />
      <InlineRefs label="Degraded stages" values={provenance.degradedStages} tone="warning" />
      {provenance.degradedReason ? <p className="fallback-note">Degraded reason: {provenance.degradedReason}</p> : null}
      <StageEntries title="Generated by stage" entries={provenance.generatedByStage} />
      <StageEntries title="Provider by stage" entries={provenance.providerByStage} />
      <StageEntries title="Model by stage" entries={provenance.modelByStage} />
      {brief.fallbackNotes.length ? (
        <div className="fallback-note-list">
          <h4>Fallback visibility</h4>
          <ul className="compact-list">
            {brief.fallbackNotes.map((note) => <li key={note}>{note}</li>)}
          </ul>
        </div>
      ) : null}
    </div>
  )
}

function StageEntries({ title, entries }: { title: string; entries: FinalCallStageEntry[] }) {
  if (!entries.length) return null
  return (
    <div className="stage-entry-list">
      <h4>{title}</h4>
      <dl>
        {entries.map((entry) => (
          <div key={`${title}:${entry.stage}:${entry.value}`}>
            <dt>{entry.stage}</dt>
            <dd>{entry.value}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

function InlineRefs({ label, values, tone }: { label: string; values: string[]; tone?: 'warning' }) {
  if (!values.length) return null
  return (
    <div className="inline-ref-row">
      <span>{label}</span>
      <div className="tag-row">
        {values.map((value) => <span key={`${label}:${value}`} className={tone === 'warning' ? 'coverage-missing' : 'subdued-pill metric-pill'}>{value}</span>)}
      </div>
    </div>
  )
}

function ModePill({ mode, compact = false }: { mode: FinalCallModeMeta; compact?: boolean }) {
  return (
    <span className={`mode-pill final-call-mode final-call-mode-${mode.tone}${compact ? ' compact' : ''}`} title={mode.description}>
      {mode.label}
    </span>
  )
}
