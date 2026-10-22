import type {
  ApiErrorEnvelope,
  AnalystRunRequest,
  AnalystRunResponse,
  ArtifactsBundle,
  Attack,
  ChallengeAssignment,
  Claim,
  ClaimSurvival,
  CoverageSummary,
  CreateSessionRequest,
  DebateConsequenceTrace,
  DebateTrace,
  DeltaItem,
  EventEnvelope,
  Evidence,
  GeoRelationships,
  HouseReport,
  HouseView,
  JsonRecord,
  PrepareSessionRequest,
  PrepareSessionResponse,
  RegimeBrief,
  Rebuttal,
  RiskReview,
  RunSessionRequest,
  RunSessionResponse,
  Session,
  SessionStatus,
  Snapshot,
  SnapshotSummary,
  Verdict,
} from '../contracts/index.js'
import { parseResearchCharts, parseResearchFeed, parseResearchReport, parseResearchSources, parseResearchStatus } from './researchValidation.js'

export interface WarRoomApiClientOptions {
  baseUrl?: string
  fetchFn?: typeof fetch
}

export interface ListSessionsParams {
  roomId?: string
  status?: SessionStatus
}

export interface ReplayEventsParams {
  lastEventId?: string
  closeAfterReplay?: boolean
}

export interface ParsedSseMessage {
  id: string | null
  event: string | null
  data: string
  retry: number | null
}

export class WarRoomApiError extends Error {
  readonly status: number
  readonly detail: ApiErrorEnvelope | null

  constructor(status: number, detail: ApiErrorEnvelope | null, fallbackMessage: string) {
    super(detail?.message ?? fallbackMessage)
    this.name = 'WarRoomApiError'
    this.status = status
    this.detail = detail
  }
}

export function createWarRoomApiClient(options: WarRoomApiClientOptions = {}) {
  const fetcher = options.fetchFn ?? globalThis.fetch.bind(globalThis)
  if (!fetcher) {
    throw new Error('War Room API client requires a fetch implementation')
  }
  const baseUrl = normalizeBaseUrl(options.baseUrl ?? '')

  return {
    listResearchReports(signal?: AbortSignal) {
      return requestJson('/api/reports', { baseUrl, fetcher, init: { signal }, validate: parseResearchFeed })
    },
    fetchResearchReport(reportId: string, signal?: AbortSignal) {
      return requestJson(`/api/reports/${encodePath(reportId)}`, { baseUrl, fetcher, init: { signal }, validate: parseResearchReport })
    },
    fetchResearchCharts(reportId: string, signal?: AbortSignal) {
      return requestJson(`/api/reports/${encodePath(reportId)}/charts`, { baseUrl, fetcher, init: { signal }, validate: parseResearchCharts })
    },
    fetchResearchSources(reportId: string, signal?: AbortSignal) {
      return requestJson(`/api/reports/${encodePath(reportId)}/sources`, { baseUrl, fetcher, init: { signal }, validate: parseResearchSources })
    },
    fetchResearchStatus(signal?: AbortSignal) {
      return requestJson('/api/research/status', { baseUrl, fetcher, init: { signal }, validate: parseResearchStatus })
    },
    createSession(request: CreateSessionRequest = {}): Promise<Session> {
      return requestJson('/api/sessions', {
        baseUrl,
        fetcher,
        init: jsonInit('POST', request),
        validate: ensureSession,
      })
    },

    listSessions(params: ListSessionsParams = {}): Promise<Session[]> {
      return requestJson(sessionListPath(params), {
        baseUrl,
        fetcher,
        validate: ensureSessionList,
      })
    },

    fetchSession(sessionId: string): Promise<Session> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}`, {
        baseUrl,
        fetcher,
        validate: ensureSession,
      })
    },

    fetchLatestSnapshot(): Promise<Snapshot> {
      return requestJson('/api/snapshots/latest', {
        baseUrl,
        fetcher,
        validate: ensureSnapshot,
      })
    },

    fetchLatestSnapshotSummary(): Promise<SnapshotSummary> {
      return requestJson('/api/snapshots/latest/summary', {
        baseUrl,
        fetcher,
        validate: ensureSnapshotSummary,
      })
    },

    async fetchLatestSnapshotExport(): Promise<string> {
      const response = await fetcher(`${baseUrl}/api/snapshots/latest/export`)
      if (!response.ok) {
        throw await buildApiError(response)
      }
      return response.text()
    },

    prepareSession(sessionId: string, request: PrepareSessionRequest): Promise<PrepareSessionResponse> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/prepare`, {
        baseUrl,
        fetcher,
        init: jsonInit('POST', request),
        validate: ensurePrepareSessionResponse,
      })
    },

    runSession(sessionId: string, request: RunSessionRequest): Promise<RunSessionResponse> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/run`, {
        baseUrl,
        fetcher,
        init: jsonInit('POST', request),
        validate: ensureRunSessionResponse,
      })
    },

    runAnalystDebate(request: AnalystRunRequest): Promise<AnalystRunResponse> {
      return requestJson('/api/analyst-runs', {
        baseUrl,
        fetcher,
        init: jsonInit('POST', request),
        validate: ensureAnalystRunResponse,
      })
    },

    fetchArtifactsBundle(sessionId: string): Promise<ArtifactsBundle> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/artifacts`, {
        baseUrl,
        fetcher,
        validate: ensureArtifactsBundle,
      })
    },

    fetchSessionEvidence(sessionId: string): Promise<Evidence[]> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/evidence`, {
        baseUrl,
        fetcher,
        validate: ensureArrayOfRecords<Evidence>,
      })
    },

    fetchEvidence(evidenceId: string): Promise<Evidence> {
      return requestJson(`/api/evidence/${encodePath(evidenceId)}`, {
        baseUrl,
        fetcher,
        validate: ensureRecordAs<Evidence>,
      })
    },

    fetchRegimeBrief(sessionId: string): Promise<RegimeBrief> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/regime-brief`, {
        baseUrl,
        fetcher,
        validate: ensureRecordAs<RegimeBrief>,
      })
    },

    fetchClaims(sessionId: string): Promise<Claim[]> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/claims`, {
        baseUrl,
        fetcher,
        validate: ensureArrayOfRecords<Claim>,
      })
    },

    fetchChallengeAssignments(sessionId: string): Promise<ChallengeAssignment[]> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/challenge-assignments`, {
        baseUrl,
        fetcher,
        validate: ensureArrayOfRecords<ChallengeAssignment>,
      })
    },

    fetchAttacks(sessionId: string): Promise<Attack[]> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/attacks`, {
        baseUrl,
        fetcher,
        validate: ensureArrayOfRecords<Attack>,
      })
    },

    fetchRebuttals(sessionId: string): Promise<Rebuttal[]> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/rebuttals`, {
        baseUrl,
        fetcher,
        validate: ensureArrayOfRecords<Rebuttal>,
      })
    },

    fetchRiskReview(sessionId: string): Promise<RiskReview> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/risk-review`, {
        baseUrl,
        fetcher,
        validate: ensureRecordAs<RiskReview>,
      })
    },

    fetchVerdicts(sessionId: string): Promise<Verdict[]> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/verdicts`, {
        baseUrl,
        fetcher,
        validate: ensureArrayOfRecords<Verdict>,
      })
    },

    fetchClaimSurvival(sessionId: string): Promise<ClaimSurvival[]> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/claim-survival`, {
        baseUrl,
        fetcher,
        validate: ensureArrayOfRecords<ClaimSurvival>,
      })
    },

    fetchDebateTrace(sessionId: string): Promise<DebateTrace> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/debate-trace`, {
        baseUrl,
        fetcher,
        validate: ensureDebateTrace,
      })
    },

    fetchHouseView(sessionId: string): Promise<HouseView> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/house-view`, {
        baseUrl,
        fetcher,
        validate: ensureHouseView,
      })
    },

    fetchDelta(sessionId: string): Promise<DeltaItem[]> {
      return requestJson(`/api/sessions/${encodePath(sessionId)}/delta`, {
        baseUrl,
        fetcher,
        validate: ensureArrayOfRecords<DeltaItem>,
      })
    },

    async fetchSessionEventsReplay(
      sessionId: string,
      params: ReplayEventsParams = {},
    ): Promise<EventEnvelope[]> {
      const query = new URLSearchParams()
      if (params.closeAfterReplay ?? true) {
        query.set('close_after_replay', 'true')
      }
      const headers = new Headers()
      if (params.lastEventId) {
        headers.set('Last-Event-Id', params.lastEventId)
      }
      const suffix = query.toString() ? `?${query.toString()}` : ''
      const response = await fetcher(
        `${baseUrl}/api/sessions/${encodePath(sessionId)}/events${suffix}`,
        { headers },
      )
      if (!response.ok) {
        throw await buildApiError(response)
      }
      return parseWarRoomEventStream(await response.text())
    },
  }
}

async function requestJson<T>(
  path: string,
  options: {
    baseUrl: string
    fetcher: typeof fetch
    init?: RequestInit
    validate: (value: unknown) => T
  },
): Promise<T> {
  const response = await options.fetcher(`${options.baseUrl}${path}`, options.init)
  if (!response.ok) {
    throw await buildApiError(response)
  }
  return options.validate(await response.json())
}

function jsonInit(method: 'POST', body: unknown): RequestInit {
  return {
    method,
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  }
}

async function buildApiError(response: Response): Promise<WarRoomApiError> {
  const payload = await safeJson(response)
  const detailCandidate = isRecord(payload) && 'detail' in payload ? payload.detail : payload
  const detail = isApiErrorEnvelope(detailCandidate) ? detailCandidate : null
  return new WarRoomApiError(response.status, detail, `War Room API request failed: ${response.status}`)
}

async function safeJson(response: Response): Promise<unknown> {
  try {
    return await response.json()
  } catch {
    return null
  }
}

function sessionListPath(params: ListSessionsParams): string {
  const query = new URLSearchParams()
  if (params.roomId) {
    query.set('room_id', params.roomId)
  }
  if (params.status) {
    query.set('status', params.status)
  }
  const suffix = query.toString()
  return suffix ? `/api/sessions?${suffix}` : '/api/sessions'
}

function normalizeBaseUrl(baseUrl: string): string {
  return baseUrl.replace(/\/+$/, '')
}

function encodePath(value: string): string {
  return encodeURIComponent(value)
}

function isApiErrorEnvelope(value: unknown): value is ApiErrorEnvelope {
  if (!isRecord(value)) {
    return false
  }
  return (
    typeof value.error_code === 'string' &&
    typeof value.message === 'string' &&
    (typeof value.session_id === 'string' || value.session_id === null) &&
    typeof value.retryable === 'boolean'
  )
}

function ensureSession(value: unknown): Session {
  const record = ensureRecord(value, 'session')
  ensureString(record.session_id, 'session.session_id')
  ensureString(record.room_id, 'session.room_id')
  ensureString(record.status, 'session.status')
  ensureString(record.created_at, 'session.created_at')
  ensureMetadata(record.metadata, 'session.metadata')
  return record as unknown as Session
}

function ensureSessionList(value: unknown): Session[] {
  return ensureArray(value, 'sessions').map(ensureSession)
}

function ensureRunSessionResponse(value: unknown): RunSessionResponse {
  const record = ensureRecord(value, 'run session response')
  ensureSession(record.session)
  ensureArray(record.artifact_refs, 'runSession.artifact_refs').forEach((item, index) =>
    ensureString(item, `runSession.artifact_refs[${index}]`),
  )
  ensureArray(record.events, 'runSession.events').forEach(ensureEventEnvelope)
  return record as unknown as RunSessionResponse
}

function ensureAnalystRunResponse(value: unknown): AnalystRunResponse {
  const record = ensureRecord(value, 'analyst run response')
  ensureSession(record.session)
  ensureArray(record.artifact_refs, 'analystRun.artifact_refs').forEach((item, index) =>
    ensureString(item, `analystRun.artifact_refs[${index}]`),
  )
  ensureRecord(record.final_report, 'analystRun.final_report')
  ensureNumber(record.debate_rounds, 'analystRun.debate_rounds')
  ensureNumber(record.final_round_index, 'analystRun.final_round_index')
  ensureString(record.stopped_reason, 'analystRun.stopped_reason')
  return record as unknown as AnalystRunResponse
}

function ensurePrepareSessionResponse(value: unknown): PrepareSessionResponse {
  const record = ensureRecord(value, 'prepare session response')
  ensureSession(record.session)
  ensureSnapshot(record.snapshot)
  return record as unknown as PrepareSessionResponse
}

function ensureSnapshot(value: unknown): Snapshot {
  const record = ensureRecord(value, 'snapshot')
  ensureString(record.snapshot_id, 'snapshot.snapshot_id')
  ensureString(record.session_id, 'snapshot.session_id')
  ensureString(record.built_at, 'snapshot.built_at')
  ensureArray(record.evidence_items, 'snapshot.evidence_items')
  ensureArray(record.packets, 'snapshot.packets')
  ensureMetadata(record.packet_sufficiency, 'snapshot.packet_sufficiency')
  ensureArray(record.translation_failure_ids, 'snapshot.translation_failure_ids')
  ensureMetadata(record.metadata, 'snapshot.metadata')
  return record as unknown as Snapshot
}

function ensureSnapshotSummary(value: unknown): SnapshotSummary {
  const record = ensureRecord(value, 'snapshot summary')
  ensureString(record.generated_at, 'snapshotSummary.generated_at')
  ensureString(record.snapshot_id, 'snapshotSummary.snapshot_id')
  ensureString(record.built_at, 'snapshotSummary.built_at')
  ensureNumber(record.total_evidence, 'snapshotSummary.total_evidence')
  ensureArray(record.countries, 'snapshotSummary.countries')
  ensureArray(record.headlines, 'snapshotSummary.headlines')
  ensureArray(record.relationships, 'snapshotSummary.relationships')
  ensureRecord(record.freshness, 'snapshotSummary.freshness')
  ensureRecord(record.coverage, 'snapshotSummary.coverage')
  if (record.source_health != null) {
    ensureArray(record.source_health, 'snapshotSummary.source_health')
  }
  ensureString(record.export_text, 'snapshotSummary.export_text')
  return record as unknown as SnapshotSummary
}

function ensureArtifactsBundle(value: unknown): ArtifactsBundle {
  const record = ensureRecord(value, 'artifacts bundle')
  ensureArray(record.evidence, 'artifacts.evidence')
  ensureArray(record.claims, 'artifacts.claims')
  ensureArray(record.challenge_assignments, 'artifacts.challenge_assignments')
  ensureArray(record.attacks, 'artifacts.attacks')
  ensureArray(record.rebuttals, 'artifacts.rebuttals')
  ensureArray(record.verdicts, 'artifacts.verdicts')
  ensureArray(record.claim_survival, 'artifacts.claim_survival')
  ensureDebateTrace(record.debate_trace)
  ensureHouseView(record.house_view)
  ensureArray(record.delta, 'artifacts.delta')
  if (record.house_report != null) {
    ensureHouseReport(record.house_report)
  }
  if (record.debate_consequence_trace != null) {
    ensureDebateConsequenceTrace(record.debate_consequence_trace)
  }
  if (record.geo_relationships != null) {
    ensureGeoRelationships(record.geo_relationships)
  }
  if (record.coverage != null) {
    ensureCoverageSummary(record.coverage)
  }
  if (record.country_briefs != null) {
    ensureArray(record.country_briefs, 'artifacts.country_briefs')
  }
  if (record.final_report != null) {
    ensureRecord(record.final_report, 'artifacts.final_report')
  }
  if (record.summary_markdown != null) {
    ensureString(record.summary_markdown, 'artifacts.summary_markdown')
  }
  return record as unknown as ArtifactsBundle
}

function ensureDebateTrace(value: unknown): DebateTrace {
  const record = ensureRecord(value, 'debate trace')
  ensureString(record.session_id, 'debateTrace.session_id')
  ensureArray(record.messages, 'debateTrace.messages')
  return record as unknown as DebateTrace
}

function ensureHouseView(value: unknown): HouseView {
  const record = ensureRecord(value, 'house view')
  ensureString(record.session_id, 'houseView.session_id')
  ensureString(record.us_view, 'houseView.us_view')
  ensureString(record.kr_view, 'houseView.kr_view')
  ensureString(record.spillover_interpretation, 'houseView.spillover_interpretation')
  ensureArray(record.dissent, 'houseView.dissent')
  return record as unknown as HouseView
}

function ensureHouseReport(value: unknown): HouseReport {
  const record = ensureRecord(value, 'house report')
  ensureString(record.title, 'houseReport.title')
  ensureString(record.summary, 'houseReport.summary')
  ensureString(record.us_view, 'houseReport.us_view')
  ensureString(record.kr_view, 'houseReport.kr_view')
  ensureString(record.spillover_interpretation, 'houseReport.spillover_interpretation')
  ensureString(record.final_call, 'houseReport.final_call')
  ensureNumber(record.confidence, 'houseReport.confidence')
  ensureArray(record.dissent, 'houseReport.dissent')
  ensureArray(record.evidence_refs, 'houseReport.evidence_refs')
  ensureArray(record.consequence_ids, 'houseReport.consequence_ids')
  if (record.final_call_brief != null) {
    const brief = ensureRecord(record.final_call_brief, 'houseReport.final_call_brief')
    if (brief.final_call != null) ensureString(brief.final_call, 'houseReport.final_call_brief.final_call')
    if (brief.macro_summary != null) ensureString(brief.macro_summary, 'houseReport.final_call_brief.macro_summary')
    if (brief.geopolitical_summary != null) ensureString(brief.geopolitical_summary, 'houseReport.final_call_brief.geopolitical_summary')
    if (brief.debate_summary != null) ensureString(brief.debate_summary, 'houseReport.final_call_brief.debate_summary')
    if (brief.generation_mode != null) ensureString(brief.generation_mode, 'houseReport.final_call_brief.generation_mode')
    ensureArray(brief.top_risks ?? [], 'houseReport.final_call_brief.top_risks')
    ensureArray(brief.evidence_cards ?? [], 'houseReport.final_call_brief.evidence_cards')
    ensureArray(brief.country_analysts ?? [], 'houseReport.final_call_brief.country_analysts')
    ensureArray(brief.analyst_runs ?? [], 'houseReport.final_call_brief.analyst_runs')
    if (brief.provenance != null) {
      ensureRecord(brief.provenance, 'houseReport.final_call_brief.provenance')
    }
  }
  return record as unknown as HouseReport
}

function ensureDebateConsequenceTrace(value: unknown): DebateConsequenceTrace {
  const record = ensureRecord(value, 'debate consequence trace')
  ensureArray(record.items, 'debateConsequenceTrace.items')
  return record as unknown as DebateConsequenceTrace
}

function ensureGeoRelationships(value: unknown): GeoRelationships {
  const record = ensureRecord(value, 'geo relationships')
  ensureArray(record.nodes, 'geoRelationships.nodes')
  ensureArray(record.arcs, 'geoRelationships.arcs')
  return record as unknown as GeoRelationships
}

function ensureCoverageSummary(value: unknown): CoverageSummary {
  const record = ensureRecord(value, 'coverage summary')
  ensureArray(record.countries_covered, 'coverage.countries_covered')
  ensureMetadata(record.packet_status, 'coverage.packet_status')
  ensureArray(record.missing_regions, 'coverage.missing_regions')
  ensureString(record.last_updated_at, 'coverage.last_updated_at')
  return record as unknown as CoverageSummary
}

function ensureEventEnvelope(value: unknown): EventEnvelope {
  const record = ensureRecord(value, 'event envelope')
  ensureString(record.event_id, 'event.event_id')
  ensureNumber(record.sequence, 'event.sequence')
  ensureString(record.event_type, 'event.event_type')
  ensureString(record.session_id, 'event.session_id')
  ensureString(record.room_id, 'event.room_id')
  ensureString(record.status, 'event.status')
  ensureString(record.timestamp, 'event.timestamp')
  ensureArray(record.artifact_refs, 'event.artifact_refs')
  return record as unknown as EventEnvelope
}

function ensureRecordAs<T>(value: unknown): T {
  return ensureRecord(value, 'record') as unknown as T
}

function ensureArrayOfRecords<T>(value: unknown): T[] {
  return ensureArray(value, 'array').map((item, index) =>
    ensureRecord(item, `array[${index}]`),
  ) as unknown as T[]
}

function ensureRecord(value: unknown, label: string): JsonRecord {
  if (!isRecord(value)) {
    throw new Error(`Expected ${label} to be an object`)
  }
  return value
}

function ensureArray(value: unknown, label: string): unknown[] {
  if (!Array.isArray(value)) {
    throw new Error(`Expected ${label} to be an array`)
  }
  return value
}

function ensureString(value: unknown, label: string): string {
  if (typeof value !== 'string' || value.length === 0) {
    throw new Error(`Expected ${label} to be a non-empty string`)
  }
  return value
}

function ensureNumber(value: unknown, label: string): number {
  if (typeof value !== 'number' || Number.isNaN(value)) {
    throw new Error(`Expected ${label} to be a number`)
  }
  return value
}

function ensureMetadata(value: unknown, label: string): Record<string, unknown> {
  if (!isRecord(value)) {
    throw new Error(`Expected ${label} to be an object`)
  }
  return value
}

function isRecord(value: unknown): value is JsonRecord {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function parseSseMessages(streamText: string): ParsedSseMessage[] {
  return streamText
    .split(/\r?\n\r?\n/)
    .map((block) => block.trimEnd())
    .filter((block) => block.length > 0 && !block.startsWith(':'))
    .map(parseSseBlock)
    .filter((message) => message.data.length > 0)
}

export function parseWarRoomEventStream(streamText: string): EventEnvelope[] {
  return parseSseMessages(streamText).map((message) => {
    const parsed = JSON.parse(message.data) as unknown
    return ensureEventEnvelope(parsed)
  })
}

function parseSseBlock(block: string): ParsedSseMessage {
  let id: string | null = null
  let event: string | null = null
  let retry: number | null = null
  const dataLines: string[] = []

  for (const line of block.split(/\r?\n/)) {
    if (line.startsWith(':')) {
      continue
    }
    const separator = line.indexOf(':')
    const field = separator === -1 ? line : line.slice(0, separator)
    const rawValue = separator === -1 ? '' : line.slice(separator + 1)
    const value = rawValue.startsWith(' ') ? rawValue.slice(1) : rawValue
    if (field === 'id') {
      id = value
    } else if (field === 'event') {
      event = value
    } else if (field === 'data') {
      dataLines.push(value)
    } else if (field === 'retry') {
      const parsed = Number(value)
      retry = Number.isFinite(parsed) ? parsed : null
    }
  }

  return { id, event, retry, data: dataLines.join('\n') }
}
