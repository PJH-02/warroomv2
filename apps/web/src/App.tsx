import { useEffect, useMemo, useState } from 'react'

import { SessionControls } from './components/WarRoomPanels'
import { MacroFeedPanel } from './components/MacroFeedPanel'
import { ExportPanel } from './components/ExportPanel'
import { RelationshipGlobe3D } from './components/RelationshipGlobe3D'
import { AnalystDebatePanel } from './components/AnalystDebatePanel'
import { FinalCallBriefPanel } from './components/FinalCallBriefPanel'
import { WarRoomTabs, type WarRoomTabId } from './components/WarRoomTabs'
import './styles/warroom.css'
import { WarRoomApiError, createWarRoomApiClient } from './api/client'
import type {
  DataMode,
  DebateMode,
  Snapshot,
  SnapshotSummary,
} from './contracts'
import { describeManualSessionError } from './manualSession'
import type {
  ArtifactBundle,
  SessionEvent,
  SessionRecord,
  SessionStatus,
} from './viewModels/sessionViewModel'
import { buildSessionViewModel } from './viewModels/sessionViewModel'
import { buildFinalCallBriefViewModel } from './viewModels/reportViewModel'
import { buildGeoRelationshipPairs, buildGlobeContextCountries, buildSnapshotRelationshipPairs, relationshipCategoryLabel } from './viewModels/relationshipViewModel'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''
const apiClient = createWarRoomApiClient({ baseUrl: API_BASE_URL })
const DEFAULT_DATA_MODE: DataMode = resolveDataMode(import.meta.env.VITE_WARROOM_DATA_MODE)
const DEFAULT_DEBATE_MODE: DebateMode = resolveDebateMode(import.meta.env.VITE_WARROOM_DEBATE_MODE)
const DEFAULT_LLM_ROLLOUT_STAGE: 'one_analyst' | 'full' = resolveLlmRolloutStage(
  import.meta.env.VITE_WARROOM_LLM_ROLLOUT_STAGE,
)

type SnapshotLoadState = 'loading' | 'ready' | 'missing' | 'failed'

export default function App() {
  const [session, setSession] = useState<SessionRecord | null>(null)
  const [events, setEvents] = useState<SessionEvent[]>([])
  const [artifactBundle, setArtifactBundle] = useState<ArtifactBundle | null>(null)
  const [status, setStatus] = useState<SessionStatus | 'idle'>('idle')
  const [error, setError] = useState<string | null>(null)
  const [latestSnapshot, setLatestSnapshot] = useState<Snapshot | null>(null)
  const [snapshotSummary, setSnapshotSummary] = useState<SnapshotSummary | null>(null)
  const [snapshotExportText, setSnapshotExportText] = useState('')
  const [snapshotLoadState, setSnapshotLoadState] = useState<SnapshotLoadState>('loading')
  const [snapshotError, setSnapshotError] = useState<string | null>(null)
  const [showMetadata, setShowMetadata] = useState(false)
  const [activeTab, setActiveTab] = useState<WarRoomTabId>('map')
  const [selectedPairId, setSelectedPairId] = useState<string | null>(null)
  const [mapSideTab, setMapSideTab] = useState<'countries' | 'issues'>('countries')

  const viewModel = useMemo(() => buildSessionViewModel(artifactBundle), [artifactBundle])
  const finalBrief = useMemo(
    () => buildFinalCallBriefViewModel(viewModel.houseReport, artifactBundle),
    [viewModel.houseReport, artifactBundle],
  )
  const relationshipPairs = useMemo(() => (
    artifactBundle?.geo_relationships
      ? buildGeoRelationshipPairs(viewModel.geoNodes, viewModel.geoArcs)
      : buildSnapshotRelationshipPairs(snapshotSummary?.relationships ?? [])
  ), [artifactBundle?.geo_relationships, snapshotSummary?.relationships, viewModel.geoArcs, viewModel.geoNodes])
  const selectedPair = relationshipPairs.find((pair) => pair.id === selectedPairId) ?? relationshipPairs[0] ?? null
  const globeCountries = useMemo(() => buildGlobeContextCountries(relationshipPairs), [relationshipPairs])

  useEffect(() => {
    void loadLatestSnapshotDashboard()
  }, [])

  useEffect(() => {
    if (relationshipPairs.length > 0 && selectedPairId == null) {
      setSelectedPairId(relationshipPairs[0].id)
    }
  }, [relationshipPairs, selectedPairId])

  async function loadLatestSnapshotDashboard() {
    setSnapshotLoadState('loading')
    setSnapshotError(null)
    try {
      const [snapshot, summary, exportText] = await Promise.all([
        apiClient.fetchLatestSnapshot(),
        apiClient.fetchLatestSnapshotSummary(),
        apiClient.fetchLatestSnapshotExport(),
      ])
      setLatestSnapshot(snapshot)
      setSnapshotSummary(summary)
      setSnapshotExportText(exportText)
      setSnapshotLoadState('ready')
    } catch (unknownError) {
      if (unknownError instanceof WarRoomApiError && unknownError.status === 404) {
        setLatestSnapshot(null)
        setSnapshotSummary(null)
        setSnapshotExportText('')
        setSnapshotLoadState('missing')
        return
      }
      setLatestSnapshot(null)
      setSnapshotSummary(null)
      setSnapshotExportText('')
      setSnapshotLoadState('failed')
      setSnapshotError(
        unknownError instanceof Error ? unknownError.message : 'Failed to load latest snapshot.',
      )
    }
  }

  async function startManualSession() {
    setError(null)
    setEvents([])
    setArtifactBundle(null)
    setStatus('created')
    setActiveTab('map')

    let eventSource: EventSource | null = null
    let sessionId: string | null = null
    try {
      const created = await createSession()
      sessionId = created.session_id
      setSession(created)
      setStatus(created.status)

      eventSource = streamSessionEvents(created.session_id, (event) => {
        setEvents((current) => mergeEvents(current, [event]))
        setStatus(event.status)
      })

      setStatus('running')
      const prepared = await prepareSession(created.session_id)
      setSession(prepared.session)
      await loadLatestSnapshotDashboard()
      const runResult = await runSession(created.session_id)
      setSession(runResult.session)
      setStatus(runResult.session.status)
      setEvents((current) => mergeEvents(current, runResult.events))

      const bundle = await fetchArtifactsBundle(created.session_id)
      setArtifactBundle(bundle)
      setActiveTab('brief')
    } catch (unknownError) {
      setError(describeManualSessionError(unknownError, sessionId))
      setStatus('failed')
    } finally {
      eventSource?.close()
    }
  }

  return (
    <main className="war-room-shell">
      <SessionControls
        session={session}
        status={status}
        error={error}
        defaultDataMode={DEFAULT_DATA_MODE}
        defaultDebateMode={DEFAULT_DEBATE_MODE}
        onStart={startManualSession}
      />

      <WarRoomTabs activeTab={activeTab} onChange={setActiveTab}>
        {activeTab === 'map' ? (
          <section className="tab-stack" aria-label="지도 / 최신 스냅샷">
            {snapshotSummary ? (
              <div className="snapshot-globe-section">
                <div className="map-stack">
                  <RelationshipGlobe3D pairs={relationshipPairs} selectedPairId={selectedPair?.id ?? null} onSelectPair={setSelectedPairId} />
                </div>
                <aside className="snapshot-globe-sidebar reference-side-panel">
                  <SnapshotStatusBar summary={snapshotSummary} snapshot={latestSnapshot} />
                  <div className="map-side-tabs" role="tablist" aria-label="지도 정보 패널">
                    <button type="button" className={mapSideTab === 'countries' ? 'map-side-tab active' : 'map-side-tab'} onClick={() => setMapSideTab('countries')}>국가 카드</button>
                    <button type="button" className={mapSideTab === 'issues' ? 'map-side-tab active' : 'map-side-tab'} onClick={() => setMapSideTab('issues')}>이슈</button>
                  </div>
                  {mapSideTab === 'countries' ? (
                    <CountryCardsPanel countries={globeCountries} />
                  ) : (
                    <IssueDigestPanel summary={snapshotSummary} exportText={snapshotExportText || snapshotSummary.export_text} />
                  )}
                </aside>
              </div>
            ) : (
              <SnapshotLoadingPanel loadState={snapshotLoadState} error={snapshotError} />
            )}
          </section>
        ) : null}

        {activeTab === 'brief' ? (
          <FinalCallBriefPanel brief={finalBrief} />
        ) : null}

        {activeTab === 'process' ? (
          <AnalystDebatePanel messages={viewModel.conversation} consequences={viewModel.consequenceTrace} />
        ) : null}
      </WarRoomTabs>

      {snapshotSummary ? (
        <section className="panel metadata-panel">
          <button
            type="button"
            className="collapsible-header"
            onClick={() => setShowMetadata(!showMetadata)}
          >
            <div className="panel-heading" style={{ marginBottom: 0 }}>
              <p className="eyebrow">Operator metadata</p>
              <h2>소스 상태 / 커버리지 세부 정보</h2>
            </div>
            <span className="toggle-indicator">{showMetadata ? '▲ 숨기기' : '▼ 보기'}</span>
          </button>
          {showMetadata ? (
            <div style={{ marginTop: '1rem' }}>
              <SnapshotMetadataDetail summary={snapshotSummary} snapshot={latestSnapshot} />
            </div>
          ) : null}
        </section>
      ) : null}
    </main>
  )
}

/* ─── Compact status bar ─── */
function SnapshotStatusBar({
  summary,
  snapshot,
}: {
  summary: SnapshotSummary
  snapshot: Snapshot | null
}) {
  const collectedAt = snapshot?._collected_at ?? null
  return (
    <div className="status-bar">
      <span className="status-bar-label">Snapshot</span>
      <span>Latest</span>
      <span className="status-bar-divider" />
      <span className="status-bar-label">Coverage</span>
      <span className={`metric-pill ${summary.coverage.overall_status === 'verified' ? 'coverage-ok' : ''}`}>
        {summary.coverage.overall_status}
      </span>
      <span className="status-bar-divider" />
      <span className="status-bar-label">Freshness</span>
      <span className={`metric-pill`}>{summary.freshness.overall_status}</span>
      <span className="status-bar-divider" />
      <span className="status-bar-label">Evidence</span>
      <span>{summary.total_evidence}</span>
      {collectedAt ? (
        <>
          <span className="status-bar-divider" />
          <span style={{ color: '#94a3b8', fontSize: '0.72rem' }}>
            Collected {new Date(collectedAt).toLocaleString()}
          </span>
        </>
      ) : null}
    </div>
  )
}

/* ─── Loading / missing / failed fallback ─── */
function SnapshotLoadingPanel({
  loadState,
  error,
}: {
  loadState: SnapshotLoadState
  error: string | null
}) {
  if (loadState === 'loading') {
    return <section className="panel">Loading latest snapshot…</section>
  }
  if (loadState === 'missing') {
    return (
      <section className="panel">
        No persisted snapshot found yet. Run the scheduler or prepare a snapshot to populate the
        dashboard.
      </section>
    )
  }
  if (loadState === 'failed') {
    return <section className="panel">Latest snapshot failed to load: {error}</section>
  }
  return null
}

/* ─── Detailed metadata (hidden by default) ─── */
function SnapshotMetadataDetail({
  summary,
  snapshot,
}: {
  summary: SnapshotSummary
  snapshot: Snapshot | null
}) {
  const preparationMetadata = snapshot?._preparation_metadata ?? {}
  const fallbackReason =
    typeof preparationMetadata.fallback_reason === 'string'
      ? preparationMetadata.fallback_reason
      : null
  const missingCountries = summary.coverage.missing_countries ?? []
  const sourceHealth = Array.isArray(summary.source_health) ? summary.source_health : []

  return (
    <>
      {fallbackReason ? (
        <p className="mode-note">Degraded live path: {fallbackReason}</p>
      ) : null}
      {missingCountries.length > 0 ? (
        <p className="mode-note">Missing countries: {missingCountries.join(', ')}</p>
      ) : null}
      {sourceHealth.length > 0 ? (
        <div className="report-link-grid" style={{ marginTop: '0.5rem' }}>
          {sourceHealth.map((item) => (
            <span
              key={item.component_id}
              className={`metric-pill ${item.status === 'healthy' ? 'coverage-ok' : item.status === 'failed' ? 'coverage-missing' : 'subdued-pill'}`}
            >
              {item.component_id}: {item.status}
            </span>
          ))}
        </div>
      ) : null}
      <div className="report-link-grid" style={{ marginTop: '0.75rem' }}>
        {summary.coverage.countries.map((c) => (
          <span
            key={c.country_scope}
            className={`metric-pill ${c.status === 'verified' ? 'coverage-ok' : c.status === 'missing' ? 'coverage-missing' : 'subdued-pill'}`}
          >
            {c.country_name}: {c.status}
          </span>
        ))}
      </div>
    </>
  )
}

function createSession(): Promise<SessionRecord> {
  return apiClient.createSession({
    room_id: 'macro-room',
    data_mode: DEFAULT_DATA_MODE,
    debate_mode: DEFAULT_DEBATE_MODE,
    metadata: {
      operator: 'frontend',
      ...(DEFAULT_DEBATE_MODE === 'llm'
        ? { llm_rollout_stage: DEFAULT_LLM_ROLLOUT_STAGE }
        : {}),
    },
  })
}

function runSession(sessionId: string) {
  return apiClient.runSession(sessionId, { attack_budget: 4 })
}

function prepareSession(sessionId: string) {
  return apiClient.prepareSession(sessionId, {
    data_mode: DEFAULT_DATA_MODE,
    debate_mode: DEFAULT_DEBATE_MODE,
  })
}

function resolveDataMode(value: string | undefined): DataMode {
  return value === 'live' ? 'live' : 'demo'
}

function resolveDebateMode(value: string | undefined): DebateMode {
  return value === 'llm' ? 'llm' : 'deterministic'
}

function resolveLlmRolloutStage(value: string | undefined): 'one_analyst' | 'full' {
  return value === 'one_analyst' ? 'one_analyst' : 'full'
}

function fetchArtifactsBundle(sessionId: string): Promise<ArtifactBundle> {
  return apiClient.fetchArtifactsBundle(sessionId)
}

function streamSessionEvents(
  sessionId: string,
  onEvent: (event: SessionEvent) => void,
): EventSource | null {
  if (typeof EventSource === 'undefined') {
    return null
  }

  const source = new EventSource(`${API_BASE_URL}/api/sessions/${sessionId}/events`)
  const eventTypes = [
    'session_started',
    'live_collection_started',
    'live_collection_completed',
    'snapshot_prepared',
    'snapshot_built',
    'regime_brief_completed',
    'openings_completed',
    'challenge_assignments_completed',
    'attacks_completed',
    'rebuttals_completed',
    'risk_review_completed',
    'verdicts_completed',
    'house_view_completed',
    'debate_trace_derived',
    'geo_projection_built',
    'house_report_built',
    'checkpoint_saved',
    'session_completed',
  ]

  for (const eventType of eventTypes) {
    source.addEventListener(eventType, (event) => {
      onEvent(JSON.parse(event.data) as SessionEvent)
    })
  }

  source.onerror = () => {
    source.close()
  }

  return source
}

function mergeEvents(current: SessionEvent[], incoming: SessionEvent[]): SessionEvent[] {
  const byId = new Map(current.map((event) => [event.event_id, event]))
  for (const event of incoming) {
    byId.set(event.event_id, event)
  }
  return [...byId.values()].sort((left, right) => left.sequence - right.sequence)
}

type CountryCardsPanelProps = {
  countries: ReturnType<typeof buildGlobeContextCountries>
}

function CountryCardsPanel({ countries }: CountryCardsPanelProps) {
  const layerLabels: Record<string, string> = {
    geopolitics: '지정학',
    resources: '자원',
    industry: '산업',
    risk: '리스크',
  }
  return (
    <div className="reference-country-card-list">
      {countries.map((country) => (
        <article key={country.code} className={country.active ? 'reference-country-card active' : 'reference-country-card'}>
          <span className={`country-layer-dot layer-${country.layer}`} />
          <div>
            <strong>{country.flag} {country.name}</strong>
            <span>{layerLabels[country.layer]} · {country.active ? 'WarRoom 활성' : '지도 맥락'}</span>
          </div>
        </article>
      ))}
    </div>
  )
}

function IssueDigestPanel({ summary, exportText }: { summary: SnapshotSummary; exportText: string }) {
  const topHeadlines = summary.headlines.slice(0, 8)
  const topRelationships = summary.relationships.slice(0, 5)
  return (
    <div className="reference-issue-digest">
      <section>
        <h3>최신 이슈 요약</h3>
        {topHeadlines.length > 0 ? topHeadlines.map((headline) => (
          <a key={headline.evidence_id} href={headline.source_url} target="_blank" rel="noopener noreferrer" className="issue-digest-item">
            <strong>{headline.title}</strong>
            <span>{headline.country_name} · {headline.source} · {headline.age}</span>
          </a>
        )) : <p className="empty-state">최신 헤드라인이 없습니다.</p>}
      </section>
      <section>
        <h3>관계 신호</h3>
        {topRelationships.map((relationship) => (
          <div key={relationship.relationship_id} className="issue-digest-item muted">
            <strong>{relationship.country_names.join(' ↔ ')}</strong>
            <span>{relationshipCategoryLabel(relationship.category)} · {relationship.channels.join(', ')}</span>
          </div>
        ))}
      </section>
      <details className="issue-export-details">
        <summary>브리핑 원문 보기</summary>
        <pre>{exportText.slice(0, 1200)}</pre>
      </details>
    </div>
  )
}
