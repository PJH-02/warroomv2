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
      <SessionControls
        session={session}
        status={status}
        error={error}
        defaultDataMode={DEFAULT_DATA_MODE}
        defaultDebateMode={DEFAULT_DEBATE_MODE}
        onStart={startManualSession}
      />
      <SnapshotStatusPanel
        loadState={snapshotLoadState}
        error={snapshotError}
        summary={snapshotSummary}
        snapshot={latestSnapshot}
      />
      {snapshotSummary ? (
        <>
          <section className="panel" aria-labelledby="snapshot-overview-title">
            <div className="panel-heading">
              <p className="eyebrow">Default product path</p>
              <h2 id="snapshot-overview-title">Latest snapshot on app boot</h2>
            </div>
            <div className="report-link-grid">
              <span className="metric-pill">
                Snapshot {snapshotSummary.snapshot_id}
              </span>
              <span className="metric-pill">
                Coverage {snapshotSummary.coverage.overall_status}
              </span>
              <span className="metric-pill">
                Freshness {snapshotSummary.freshness.overall_status}
              </span>
              <span className="metric-pill">
                Evidence {snapshotSummary.total_evidence}
              </span>
            </div>
            <p className="hero-copy">
              The dashboard now boots from the latest persisted snapshot. Manual session/debate runs
              remain optional and are shown below only when explicitly started.
            </p>
          </section>
          <SnapshotRelationshipsPanel relationships={snapshotSummary.relationships} />
          <div className="macro-grid">
            <MacroFeedPanel
              countries={snapshotSummary.countries}
              headlines={snapshotSummary.headlines}
            />
            <ExportPanel exportText={snapshotExportText || snapshotSummary.export_text} />
          </div>
        </>
      ) : null}
      {artifactBundle ? (
        <section className="manual-lane" aria-labelledby="manual-lane-title">
          <div className="panel-heading">
            <p className="eyebrow">Optional manual lane</p>
            <h2 id="manual-lane-title">Manual debate/session results</h2>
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
    </main>
  )
}

function SnapshotStatusPanel({
  loadState,
  error,
  summary,
  snapshot,
}: {
  loadState: SnapshotLoadState
  error: string | null
  summary: SnapshotSummary | null
  snapshot: Snapshot | null
}) {
  if (loadState === 'loading') {
    return <section className="panel">Loading latest snapshot…</section>
  }
  if (loadState === 'missing') {
    return (
      <section className="panel">
        No persisted snapshot found yet. Prepare one backend snapshot or run the scheduler to make
        the default dashboard path available.
      </section>
    )
  }
  if (loadState === 'failed') {
    return <section className="panel">Latest snapshot failed to load: {error}</section>
  }
  const collectedAt = snapshot?._collected_at ?? null
  const preparationMetadata = snapshot?._preparation_metadata ?? {}
  const fallbackReason =
    typeof preparationMetadata.fallback_reason === 'string'
      ? preparationMetadata.fallback_reason
      : null
  const missingCountries = summary?.coverage.missing_countries ?? []
  const sourceHealth = Array.isArray(summary?.source_health) ? summary.source_health : []
  return (
    <section className="panel">
      <div className="panel-heading">
        <p className="eyebrow">Snapshot truth</p>
        <h2>Latest snapshot ready: {snapshot?.snapshot_id ?? summary?.snapshot_id ?? 'unknown'}</h2>
      </div>
      <div className="report-link-grid">
        <span className="metric-pill">
          Coverage {summary?.coverage.overall_status ?? 'unknown'}
        </span>
        <span className="metric-pill">
          Freshness {summary?.freshness.overall_status ?? 'unknown'}
        </span>
        <span className="metric-pill">
          Collected {collectedAt ? new Date(collectedAt).toLocaleString() : 'unknown'}
        </span>
      </div>
      {fallbackReason ? (
        <p className="mode-note">Degraded live path: {fallbackReason}</p>
      ) : (
        <p className="mode-note">No fallback reason recorded for the latest snapshot.</p>
      )}
      {missingCountries.length > 0 ? (
        <p className="mode-note">Missing countries: {missingCountries.join(', ')}</p>
      ) : null}
      {sourceHealth.length > 0 ? (
        <p className="mode-note">
          Source health: {sourceHealth.map((item) => `${item.component_id}:${item.status}`).join(' · ')}
        </p>
      ) : null}
    </section>
  )
}

function SnapshotRelationshipsPanel({
  relationships,
}: {
  relationships: SnapshotRelationship[]
}) {
  return (
    <section className="panel" aria-labelledby="relationship-panel-title">
      <div className="panel-heading">
        <p className="eyebrow">Relationship MVP</p>
        <h2 id="relationship-panel-title">Country relationships from snapshot evidence</h2>
      </div>
      {relationships.length > 0 ? (
        <div className="report-card-grid">
          {relationships.map((relationship) => (
            <article key={relationship.relationship_id}>
              <h3>{relationship.country_names.join(' ↔ ')}</h3>
              <p>{relationship.summary}</p>
              <p className="data-note">
                {relationship.label} · {relationship.coverage_status} · {relationship.channels.join(', ')}
              </p>
              <ul className="compact-list">
                {relationship.source_urls.slice(0, 3).map((sourceUrl) => (
                  <li key={sourceUrl}>
                    <a href={sourceUrl} target="_blank" rel="noopener noreferrer">
                      {sourceUrl}
                    </a>
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      ) : (
        <p className="empty-state">No relationship entries are available in the latest snapshot.</p>
      )}
    </section>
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
