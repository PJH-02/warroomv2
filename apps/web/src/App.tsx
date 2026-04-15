import { useMemo, useState } from 'react'

import {
  ConsequenceTracePanel,
  ConversationPanel,
  CountryDetailPanel,
  DebateDrillDown,
  GlobePanel,
  HouseReportPanel,
  ProgressShell,
  SessionControls,
} from './components/WarRoomPanels'
import './styles/warroom.css'
import { createWarRoomApiClient } from './api/client'
import type { DataMode, DebateMode } from './contracts'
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
const DEFAULT_DATA_MODE = resolveDataMode(import.meta.env.VITE_WARROOM_DATA_MODE)
const DEFAULT_DEBATE_MODE = resolveDebateMode(import.meta.env.VITE_WARROOM_DEBATE_MODE)

export default function App() {
  const [session, setSession] = useState<SessionRecord | null>(null)
  const [events, setEvents] = useState<SessionEvent[]>([])
  const [artifactBundle, setArtifactBundle] = useState<ArtifactBundle | null>(null)
  const [status, setStatus] = useState<SessionStatus | 'idle'>('idle')
  const [selectedMessageId, setSelectedMessageId] = useState<string | null>(null)
  const [selectedCountryCode, setSelectedCountryCode] = useState<string | null>(null)
  const [selectedConsequenceId, setSelectedConsequenceId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const viewModel = useMemo(() => buildSessionViewModel(artifactBundle), [artifactBundle])
  const selectedMessage =
    viewModel.conversation.find((message) => message.id === selectedMessageId) ??
    viewModel.conversation[0] ??
    null
  const effectiveSelectedCountryCode = selectedCountryCode ?? viewModel.countryDetails[0]?.countryCode ?? null
  const selectedCountry =
    viewModel.countryDetails.find((country) => country.countryCode === effectiveSelectedCountryCode) ??
    null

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
      <SessionControls session={session} status={status} error={error} onStart={startManualSession} />
      <div className="top-grid">
        <HouseReportPanel
          report={viewModel.houseReport}
          coverage={viewModel.coverage}
          latestAnalysis={viewModel.latestAnalysis}
        />
        <GlobePanel
          nodes={viewModel.geoNodes}
          arcs={viewModel.geoArcs}
          selectedCountryCode={effectiveSelectedCountryCode}
          selectedConsequenceId={selectedConsequenceId}
          onSelectCountry={setSelectedCountryCode}
        />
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
    </main>
  )
}

function createSession(): Promise<SessionRecord> {
  return apiClient.createSession({
    room_id: 'macro-room',
    data_mode: DEFAULT_DATA_MODE,
    debate_mode: DEFAULT_DEBATE_MODE,
    metadata: { operator: 'frontend' },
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
