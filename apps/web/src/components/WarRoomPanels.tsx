import type {
  ArtifactBundle,
  CountryDetail,
  DebateMessage,
  GeoArc,
  GeoNode,
  HouseReport,
  LatestAnalysis,
  SessionEvent,
  SessionRecord,
  SessionStatus,
} from '../viewModels/sessionViewModel'
import { formatPhaseLabel, formatRoleLabel } from '../viewModels/sessionViewModel'
import type { CoverageSummary, DebateConsequenceItem } from '../contracts'

type SessionControlsProps = {
  session: SessionRecord | null
  status: SessionStatus | 'idle'
  error: string | null
  defaultDataMode: string
  defaultDebateMode: string
  onStart: () => void
}

export function SessionControls({ session, status, error, defaultDataMode, defaultDebateMode, onStart }: SessionControlsProps) {
  const isBusy = status === 'created' || status === 'running'
  const dataMode = (typeof session?.metadata?.data_mode === 'string' ? session.metadata.data_mode : null) || defaultDataMode
  const debateMode =
    (typeof session?.metadata?.debate_mode === 'string' ? session.metadata.debate_mode : null) || defaultDebateMode
  const fallbackReason =
    typeof session?.metadata?.fallback_reason === 'string' ? session.metadata.fallback_reason : null
  const moderatorMode =
    typeof session?.metadata?.moderator_mode === 'string' ? session.metadata.moderator_mode : null
  const llmRolloutStage =
    typeof session?.metadata?.llm_rollout_stage === 'string'
      ? session.metadata.llm_rollout_stage
      : null

  return (
    <section className="panel hero-panel" aria-labelledby="war-room-title">
      <div>
        <p className="eyebrow">House-view-first macro committee</p>
        <h1 id="war-room-title">AI Analyst War Room</h1>
        <p className="hero-copy">
          Freeze one evidence snapshot, surface the final house call, then trace which debate
          turns and country spillovers kept or changed that conclusion.
        </p>
      </div>
      <div className="session-card" aria-live="polite">
        <span className={`status-pill status-${status}`}>{statusLabel(status)}</span>
        {dataMode || debateMode ? (
          <div className="mode-row">
            {dataMode ? <span className="mode-pill">Data: {formatModeLabel(dataMode)}</span> : null}
            {debateMode ? (
              <span className="mode-pill">Debate: {formatModeLabel(debateMode)}</span>
            ) : null}
            {moderatorMode ? (
              <span className="mode-pill">Moderator: {formatModeLabel(moderatorMode)}</span>
            ) : null}
            {debateMode === 'llm' && llmRolloutStage ? (
              <span className="mode-pill">LLM rollout: {formatModeLabel(llmRolloutStage)}</span>
            ) : null}
          </div>
        ) : null}
        <button type="button" className="primary-action" disabled={isBusy} onClick={onStart}>
          {isBusy ? 'Running session…' : 'Start manual session'}
        </button>
        <dl>
          <div>
            <dt>Session</dt>
            <dd>{session?.session_id ?? 'Not started'}</dd>
          </div>
          <div>
            <dt>Room</dt>
            <dd>{session?.room_id ?? 'macro-room'}</dd>
          </div>
        </dl>
        {fallbackReason ? <p className="mode-note">Fallback: {formatModeLabel(fallbackReason)}</p> : null}
        {error ? <p className="error-banner">{error}</p> : null}
      </div>
    </section>
  )
}

type HouseReportPanelProps = {
  report: HouseReport | null
  coverage: CoverageSummary | null
  latestAnalysis: LatestAnalysis | null
  selectedConsequenceId: string | null
  selectedCountryCode: string | null
  onSelectConsequence: (consequenceId: string) => void
  onSelectCountry: (countryCode: string) => void
}

export function HouseReportPanel({
  report,
  coverage,
  latestAnalysis,
  selectedConsequenceId,
  selectedCountryCode,
  onSelectConsequence,
  onSelectCountry,
}: HouseReportPanelProps) {
  return (
    <section className="panel report-panel" aria-labelledby="house-report-title">
      <div className="panel-heading">
        <p className="eyebrow">Primary narrative</p>
        <h2 id="house-report-title">House result report</h2>
      </div>
      {report ? (
        <div className="report-grid">
          <article className="wide-card report-hero-card">
            <div className="report-meta-row">
              <span className="metric-pill">Confidence {Math.round(report.confidence * 100)}%</span>
              {coverage?.countries_covered.map((country) => (
                <span key={country} className="metric-pill subdued-pill">
                  {country.toUpperCase()}
                </span>
              ))}
            </div>
            <h3>{report.title}</h3>
            <p>{report.summary}</p>
            <p className="data-note">{report.final_call}</p>
          </article>
          <article>
            <h3>U.S. view</h3>
            <p>{report.us_view}</p>
          </article>
          <article>
            <h3>Korea view</h3>
            <p>{report.kr_view}</p>
          </article>
          <article className="wide-card">
            <h3>Spillover interpretation</h3>
            <p>{report.spillover_interpretation}</p>
          </article>
          <article>
            <h3>Evidence refs</h3>
            <EvidenceRefs refs={report.evidence_refs} />
          </article>
          <article>
            <h3>Linked consequence paths</h3>
            {report.consequence_ids.length > 0 ? (
              <div className="report-link-grid">
                {report.consequence_ids.map((consequenceId) => (
                  <button
                    key={consequenceId}
                    type="button"
                    className={
                      consequenceId === selectedConsequenceId
                        ? 'metric-pill report-link-button selected'
                        : 'metric-pill report-link-button'
                    }
                    onClick={() => onSelectConsequence(consequenceId)}
                  >
                    {consequenceId}
                  </button>
                ))}
              </div>
            ) : (
              <p>No consequence trace links attached yet.</p>
            )}
          </article>
          <article>
            <h3>Country drill-down</h3>
            {coverage?.countries_covered.length ? (
              <div className="report-link-grid">
                {coverage.countries_covered
                  .filter((country) => country !== 'global')
                  .map((country) => (
                    <button
                      key={country}
                      type="button"
                      className={
                        country === selectedCountryCode
                          ? 'metric-pill report-link-button selected'
                          : 'metric-pill report-link-button'
                      }
                      onClick={() => onSelectCountry(country)}
                    >
                      {country.toUpperCase()}
                    </button>
                  ))}
              </div>
            ) : (
              <p>Country drill-down appears after projection coverage is available.</p>
            )}
          </article>
          <article>
            <h3>Dissent preserved</h3>
            {report.dissent.length > 0 ? (
              <ul className="compact-list">
                {report.dissent.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            ) : (
              <p>No dissent recorded for this run.</p>
            )}
          </article>
          <article className="wide-card coverage-card">
            <h3>Runtime truth and coverage</h3>
            {coverage ? (
              <>
                <p className="data-note">Updated {new Date(coverage.last_updated_at).toLocaleString()}</p>
                <div className="coverage-grid">
                  {Object.entries(coverage.packet_status).map(([packet, isSufficient]) => (
                    <span key={packet} className={isSufficient ? 'coverage-ok' : 'coverage-missing'}>
                      {packet}: {isSufficient ? 'trusted' : 'missing'}
                    </span>
                  ))}
                </div>
                {coverage.missing_regions.length > 0 ? (
                  <p className="mode-note">Missing regions: {coverage.missing_regions.join(', ')}</p>
                ) : (
                  <p className="mode-note">All required regions cleared packet sufficiency checks.</p>
                )}
              </>
            ) : (
              <p className="empty-state">Coverage appears after snapshot preparation completes.</p>
            )}
          </article>
          {latestAnalysis ? (
            <article className="wide-card">
              <h3>Latest analysis turn</h3>
              <p>{latestAnalysis.summary}</p>
              <p className="data-note">{latestAnalysis.title}</p>
            </article>
          ) : null}
        </div>
      ) : (
        <p className="empty-state">House report appears after the committee synthesis completes.</p>
      )}
    </section>
  )
}


type ConsequenceTracePanelProps = {
  items: DebateConsequenceItem[]
  selectedConsequenceId: string | null
  onSelectConsequence: (itemId: string) => void
  onSelectMessage: (messageId: string) => void
  onSelectCountry: (countryCode: string) => void
}

export function ConsequenceTracePanel({
  items,
  selectedConsequenceId,
  onSelectConsequence,
  onSelectMessage,
  onSelectCountry,
}: ConsequenceTracePanelProps) {
  return (
    <section className="panel consequence-panel" aria-labelledby="consequence-title">
      <div className="panel-heading">
        <p className="eyebrow">Consequence trace</p>
        <h2 id="consequence-title">What moved or sustained the final call</h2>
      </div>
      <ol className="conversation-list">
        {items.length > 0 ? (
          items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className={item.id === selectedConsequenceId ? 'turn-card selected' : 'turn-card'}
                onClick={() => {
                  onSelectConsequence(item.id)
                  if (item.message_ids && item.message_ids.length > 0) {
                    onSelectMessage(item.message_ids[0])
                  }
                  if (item.affected_countries && item.affected_countries.length > 0) {
                    onSelectCountry(item.affected_countries[0])
                  }
                }}
              >
                <span className="role-label">{item.label}</span>
                <span className="phase-label">{item.type}</span>
                <span className="turn-text">{item.summary}</span>
                <span className="data-note">
                  Countries: {item.affected_countries.map((country) => country.toUpperCase()).join(', ')}
                </span>
                <EvidenceRefs refs={item.evidence_refs} />
              </button>
            </li>
          ))
        ) : (
          <li className="empty-state">Consequence trace appears after the debate trace is derived.</li>
        )}
      </ol>
    </section>
  )
}

type CountryDetailPanelProps = {
  country: CountryDetail | null
}

export function CountryDetailPanel({ country }: CountryDetailPanelProps) {
  return (
    <aside className="panel country-panel" aria-labelledby="country-detail-title">
      <div className="panel-heading">
        <p className="eyebrow">Country drawer</p>
        <h2 id="country-detail-title">Country impact brief</h2>
      </div>
      {country ? (
        <article>
          <h3>{country.countryName}</h3>
          <p className="phase-label">{country.region}</p>
          <p>{country.summary}</p>
          <p className="data-note">Top evidence: {country.topEvidenceTitle}</p>
          {country.topChannels.length > 0 ? (
            <p className="tag-row">Channels: {country.topChannels.join(' · ')}</p>
          ) : null}
          <EvidenceRefs refs={country.evidenceRefs} />
          {country.consequenceIds.length > 0 ? (
            <p className="mode-note">Linked consequences: {country.consequenceIds.join(', ')}</p>
          ) : null}
        </article>
      ) : (
        <p className="empty-state">Select a country on the globe to inspect its brief.</p>
      )}
    </aside>
  )
}

type ProgressShellProps = {
  events: SessionEvent[]
}

export function ProgressShell({ events }: ProgressShellProps) {
  const orderedEvents = [...events].sort((left, right) => left.sequence - right.sequence)

  return (
    <section className="panel" aria-labelledby="progress-title">
      <div className="panel-heading">
        <p className="eyebrow">Live progress shell</p>
        <h2 id="progress-title">Run milestones</h2>
      </div>
      <ol className="progress-list">
        {orderedEvents.length > 0 ? (
          orderedEvents.map((event) => (
            <li key={event.event_id || `${event.event_type}-${event.sequence}`}>
              <span className="sequence">{event.sequence}</span>
              <div>
                <strong>{formatPhaseLabel(event.round_name ?? event.event_type)}</strong>
                <p>{event.message ?? formatPhaseLabel(event.event_type)}</p>
              </div>
            </li>
          ))
        ) : (
          <li className="empty-state">Waiting for the manual session trigger.</li>
        )}
      </ol>
    </section>
  )
}

type ConversationPanelProps = {
  messages: DebateMessage[]
  selectedMessageId: string | null
  onSelectMessage: (messageId: string) => void
}

export function ConversationPanel({
  messages,
  selectedMessageId,
  onSelectMessage,
}: ConversationPanelProps) {
  return (
    <section className="panel conversation-panel" aria-labelledby="conversation-title">
      <div className="panel-heading">
        <p className="eyebrow">Debate chain</p>
        <h2 id="conversation-title">Recent-run conversation</h2>
      </div>
      <ol className="conversation-list">
        {messages.length > 0 ? (
          messages.map((message) => (
            <li key={message.id}>
              <button
                type="button"
                className={message.id === selectedMessageId ? 'turn-card selected' : 'turn-card'}
                onClick={() => onSelectMessage(message.id)}
              >
                <span className="turn-index">Turn {message.turn_index}</span>
                <span className="role-label">{formatRoleLabel(message.role)}</span>
                <span className="phase-label">{formatPhaseLabel(message.phase)}</span>
                {message.phase === 'macro_pre_read' ? (
                  <span className="pre-read-badge">Pre-read</span>
                ) : null}
                <span className="turn-text">{message.text}</span>
                <span className="data-note">Data used: {message.short_data_used_note}</span>
              </button>
            </li>
          ))
        ) : (
          <li className="empty-state">
            No debate turns yet. Start a session to see full role-labeled history.
          </li>
        )}
      </ol>
    </section>
  )
}

type DebateDrillDownProps = {
  selectedMessage: DebateMessage | null
  bundle: ArtifactBundle | null
}

export function DebateDrillDown({ selectedMessage, bundle }: DebateDrillDownProps) {
  const evidenceById = new Map((bundle?.evidence ?? []).map((item) => [item.evidence_id, item]))

  return (
    <aside className="panel drilldown-panel" aria-labelledby="drilldown-title">
      <div className="panel-heading">
        <p className="eyebrow">Drill-down</p>
        <h2 id="drilldown-title">Debate detail</h2>
      </div>
      {selectedMessage ? (
        <article>
          <h3>
            Turn {selectedMessage.turn_index}: {formatRoleLabel(selectedMessage.role)}
          </h3>
          <p className="phase-label">{formatPhaseLabel(selectedMessage.phase)}</p>
          <p>{selectedMessage.text}</p>
          <p className="data-note">Data used: {selectedMessage.short_data_used_note}</p>
          <EvidenceRefs refs={selectedMessage.evidence_refs} />
          {selectedMessage.evidence_refs.length > 0 ? (
            <ul className="evidence-detail-list">
              {selectedMessage.evidence_refs.map((ref) => {
                const evidence = evidenceById.get(ref)
                return (
                  <li key={ref}>
                    <strong>{ref}</strong>
                    <span>{evidence?.title ?? 'Evidence detail unavailable in bundle'}</span>
                  </li>
                )
              })}
            </ul>
          ) : null}
        </article>
      ) : (
        <p className="empty-state">Select a debate turn to inspect refs and data-use notes.</p>
      )}
    </aside>
  )
}

type EvidenceRefsProps = {
  refs: string[]
}

function EvidenceRefs({ refs }: EvidenceRefsProps) {
  if (refs.length === 0) {
    return <p className="refs empty-refs">Evidence refs: none attached to this turn.</p>
  }

  return <p className="refs">Evidence refs: {refs.join(', ')}</p>
}

function statusLabel(status: SessionStatus | 'idle'): string {
  if (status === 'needs_manual_review') {
    return 'needs manual review'
  }
  return status
}

function formatModeLabel(value: string): string {
  return value
    .split('_')
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}
