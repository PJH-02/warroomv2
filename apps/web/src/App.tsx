import { lazy, Suspense, useEffect, useMemo, useState } from 'react'

import {
  ConsequenceTracePanel,
  ConversationPanel,
  CountryDetailPanel,
  DebateDrillDown,
  HouseReportPanel,
  ProgressShell,
  SessionControls,
} from './components/WarRoomPanels'
import { MacroFeedPanel } from './components/MacroFeedPanel'
import { ExportPanel } from './components/ExportPanel'
import SnapshotGlobePanel from './components/SnapshotGlobePanel'
import './styles/warroom.css'
import { WarRoomApiError, createWarRoomApiClient } from './api/client'
import type {
  DataMode,
  DebateMode,
  Snapshot,
  SnapshotRelationship,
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

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''
const apiClient = createWarRoomApiClient({ baseUrl: API_BASE_URL })
const DEFAULT_DATA_MODE: DataMode = resolveDataMode(import.meta.env.VITE_WARROOM_DATA_MODE)
const DEFAULT_DEBATE_MODE: DebateMode = resolveDebateMode(import.meta.env.VITE_WARROOM_DEBATE_MODE)
const DEFAULT_LLM_ROLLOUT_STAGE: 'one_analyst' | 'full' = resolveLlmRolloutStage(
  import.meta.env.VITE_WARROOM_LLM_ROLLOUT_STAGE,
)
const GlobePanel = lazy(async () => import('./components/GlobePanel'))

type SnapshotLoadState = 'loading' | 'ready' | 'missing' | 'failed'

export default function App() {
  const [session, setSession] = useState<SessionRecord | null>(null)
  const [events, setEvents] = useState<SessionEvent[]>([])
  const [artifactBundle, setArtifactBundle] = useState<ArtifactBundle | null>(null)
  const [status, setStatus] = useState<SessionStatus | 'idle'>('idle')
  const [selectedMessageId, setSelectedMessageId] = useState<string | null>(null)
  const [selectedCountryCode, setSelectedCountryCode] = useState<string | null>(null)
  const [selectedConsequenceId, setSelectedConsequenceId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [latestSnapshot, setLatestSnapshot] = useState<Snapshot | null>(null)
  const [snapshotSummary, setSnapshotSummary] = useState<SnapshotSummary | null>(null)
  const [snapshotExportText, setSnapshotExportText] = useState('')
  const [snapshotLoadState, setSnapshotLoadState] = useState<SnapshotLoadState>('loading')
  const [snapshotError, setSnapshotError] = useState<string | null>(null)
  const [showMetadata, setShowMetadata] = useState(false)

  const viewModel = useMemo(() => buildSessionViewModel(artifactBundle), [artifactBundle])
  const selectedMessage =
    viewModel.conversation.find((message) => message.id === selectedMessageId) ??
    viewModel.conversation[0] ??
    null
  const effectiveSelectedCountryCode =
    selectedCountryCode ?? viewModel.countryDetails[0]?.countryCode ?? null
  const selectedCountry =
    viewModel.countryDetails.find(
      (country) => country.countryCode === effectiveSelectedCountryCode,
    ) ?? null

  useEffect(() => {
    void loadLatestSnapshotDashboard()
  }, [])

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
    setSelectedMessageId(null)
    setSelectedCountryCode(null)
    setSelectedConsequenceId(null)
    setStatus('created')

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
      setSelectedMessageId(bundle.debate_trace?.messages[0]?.id ?? null)
      setSelectedCountryCode(bundle.geo_relationships?.nodes[0]?.country_code ?? null)
      setSelectedConsequenceId(bundle.debate_consequence_trace?.items[0]?.id ?? null)
    } catch (unknownError) {
      setError(describeManualSessionError(unknownError, sessionId))
      setStatus('failed')
    } finally {
      eventSource?.close()
    }
  }

  return (
    <main className="war-room-shell">
      {/* ─── 1. Hero + Session Controls ─── */}
      <SessionControls
        session={session}
        status={status}
        error={error}
        defaultDataMode={DEFAULT_DATA_MODE}
        defaultDebateMode={DEFAULT_DEBATE_MODE}
        onStart={startManualSession}
      />

      {/* ─── 2. Globe + Relationships (always visible) ─── */}
      {snapshotSummary ? (
        <div className="snapshot-globe-section">
          <SnapshotGlobePanel relationships={snapshotSummary.relationships} />
          <div className="snapshot-globe-sidebar">
            <SnapshotStatusBar summary={snapshotSummary} snapshot={latestSnapshot} />
            {snapshotSummary.relationships.length > 0 ? (
              snapshotSummary.relationships.slice(0, 6).map((rel) => (
                <div key={rel.relationship_id} className="relationship-chip">
                  <div className="relationship-chip-header">
                    <span className="relationship-chip-countries">
                      {rel.country_names.join(' ↔ ')}
                    </span>
                    <span className="relationship-chip-label">{rel.label}</span>
                  </div>
                  <p className="relationship-chip-summary">{rel.summary}</p>
                  <div className="relationship-chip-channels">
                    {rel.channels.map((ch) => (
                      <span key={ch} className="channel-tag">{ch}</span>
                    ))}
                  </div>
                </div>
              ))
            ) : (
              <p className="empty-state">No relationship entries in latest snapshot.</p>
            )}
          </div>
        </div>
      ) : (
        <SnapshotLoadingPanel loadState={snapshotLoadState} error={snapshotError} />
      )}

      {/* ─── 3. Analyst Debate & Report (when manual session run) ─── */}
      {artifactBundle ? (
        <section className="manual-lane" aria-labelledby="manual-lane-title">
          <div className="panel-heading">
            <p className="eyebrow">AI analyst debate results</p>
            <h2 id="manual-lane-title">House report &amp; debate trace</h2>
          </div>
          <div className="top-grid">
            <HouseReportPanel
              report={viewModel.houseReport}
              coverage={viewModel.coverage}
              latestAnalysis={viewModel.latestAnalysis}
              selectedConsequenceId={selectedConsequenceId}
              selectedCountryCode={effectiveSelectedCountryCode}
              onSelectConsequence={setSelectedConsequenceId}
              onSelectCountry={setSelectedCountryCode}
            />
            <Suspense fallback={<section className="panel">Loading globe…</section>}>
              <GlobePanel
                nodes={viewModel.geoNodes}
                arcs={viewModel.geoArcs}
                selectedCountryCode={effectiveSelectedCountryCode}
                selectedConsequenceId={selectedConsequenceId}
                onSelectCountry={setSelectedCountryCode}
              />
            </Suspense>
          </div>
          <div className="content-grid">
            <div className="main-stack">
              <ConsequenceTracePanel
                items={viewModel.consequenceTrace}
                selectedConsequenceId={selectedConsequenceId}
                onSelectConsequence={setSelectedConsequenceId}
                onSelectMessage={setSelectedMessageId}
                onSelectCountry={setSelectedCountryCode}
              />
              <ConversationPanel
                messages={viewModel.conversation}
                selectedMessageId={selectedMessage?.id ?? null}
                onSelectMessage={setSelectedMessageId}
              />
            </div>
            <div className="side-stack">
              <CountryDetailPanel country={selectedCountry} />
              <ProgressShell events={events} />
              <DebateDrillDown selectedMessage={selectedMessage} bundle={artifactBundle} />
            </div>
          </div>
        </section>
      ) : null}

      {/* ─── 4. Macro Data Feed + Headlines ─── */}
      {snapshotSummary ? (
        <div className="macro-grid">
          <MacroFeedPanel
            countries={snapshotSummary.countries}
            headlines={snapshotSummary.headlines}
          />
          <ExportPanel exportText={snapshotExportText || snapshotSummary.export_text} />
        </div>
      ) : null}

      {/* ─── 5. Detailed Metadata (collapsible) ─── */}
      {snapshotSummary ? (
        <section className="panel">
          <div
            className="collapsible-header"
            onClick={() => setShowMetadata(!showMetadata)}
          >
            <div className="panel-heading" style={{ marginBottom: 0 }}>
              <p className="eyebrow">Snapshot metadata</p>
              <h2>Coverage details &amp; source health</h2>
            </div>
            <span className="toggle-indicator">{showMetadata ? '▲ Hide' : '▼ Show'}</span>
          </div>
          {showMetadata ? (
            <div style={{ marginTop: '1rem' }}>
              <SnapshotMetadataDetail
                summary={snapshotSummary}
                snapshot={latestSnapshot}
              />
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
      <span>{summary.snapshot_id}</span>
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
  return value === 'full' ? 'full' : 'one_analyst'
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
