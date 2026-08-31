export type JsonValue =
  | string
  | number
  | boolean
  | null
  | JsonValue[]
  | { [key: string]: JsonValue }

export type JsonRecord = Record<string, JsonValue>
export type IsoDateTimeString = string

export type SessionStatus =
  | 'created'
  | 'running'
  | 'completed'
  | 'failed'
  | 'needs_manual_review'

export type DataMode = 'demo' | 'live'
export type DebateMode = 'deterministic' | 'llm'

export type CountryScope = 'us' | 'kr' | 'eu' | 'jp' | 'cn' | 'global'
export type EvidenceCategory =
  | 'macro_series'
  | 'official_release'
  | 'news'
  | 'x_post'
  | 'market_proxy'
export type PacketBucket = 'US_PACKET' | 'KR_PACKET' | 'EU_PACKET' | 'JP_PACKET' | 'CN_PACKET' | 'GLOBAL_SPILLOVER_PACKET'
export type RuntimePhase =
  | 'session_build'
  | 'macro_pre_read'
  | 'opening_claims'
  | 'moderator_selection'
  | 'attack_drafts'
  | 'rebuttals'
  | 'risk_review'
  | 'arbitration'
  | 'pm_challenger_pass'
  | 'pm_synthesis'
export type AssetScope =
  | 'us_equities'
  | 'us_growth_tech'
  | 'us_rates'
  | 'kr_equities'
  | 'kr_rates_fx'
  | 'real_assets'
  | 'em_spillover'
export type SpilloverChannel =
  | 'rates'
  | 'usd'
  | 'exports'
  | 'semiconductors'
  | 'risk_sentiment'
  | 'liquidity'
  | 'commodities'
  | 'trade'
  | 'geopolitics'
export type Stance =
  | 'bullish'
  | 'bearish'
  | 'neutral'
  | 'steepening'
  | 'flattening'
  | 'easing'
  | 'tightening'
export type RoleId =
  | 'evidence_curator'
  | 'macro_analyst'
  | 'geopolitical_analyst'
  | 'critic'
  | 'report_writer'
  | 'macro_regime_analyst'
  | 'us_equity_manager'
  | 'us_growth_tech_manager'
  | 'us_rates_manager'
  | 'korea_equity_manager'
  | 'korea_rates_fx_manager'
  | 'real_assets_manager'
  | 'em_spillover_manager'
  | 'moderator'
  | 'risk_manager'
  | 'arbiter'
  | 'portfolio_manager'
export type TranslationStatus = 'not_needed' | 'translated' | 'failed'
export type ClaimAction =
  | 'keep'
  | 'reduce_confidence'
  | 'partial_retract'
  | 'split_claim'
  | 'add_evidence'
  | 'narrow_scope'
  | 'withdraw'
export type VerdictOutcome = 'accepted' | 'weakened' | 'unresolved' | 'rejected'

export interface ApiErrorEnvelope {
  error_code: string
  message: string
  session_id: string | null
  retryable: boolean
}

export interface Session {
  session_id: string
  room_id: string
  status: SessionStatus
  created_at: IsoDateTimeString
  started_at: IsoDateTimeString | null
  completed_at: IsoDateTimeString | null
  snapshot_id: string | null
  metadata: Record<string, unknown>
}

export interface CreateSessionRequest {
  room_id?: string
  session_id?: string | null
  metadata?: Record<string, unknown>
  data_mode?: DataMode
  debate_mode?: DebateMode
}

export interface PacketCoverage {
  official_or_release_items: number
  market_proxy_items: number
  total_items: number
  spillover_channels: string[]
  required_series_present: string[]
}

export interface PacketSufficiency {
  bucket: PacketBucket
  is_sufficient: boolean
  missing_requirements: string[]
  coverage: PacketCoverage
}

export interface Packet {
  packet_id: string
  session_id: string
  snapshot_id: string
  bucket: PacketBucket
  evidence_ids: string[]
  generated_at: IsoDateTimeString
}

export interface Evidence {
  evidence_id: string
  semantic_key: string | null
  provider: string
  source_family: string
  category: EvidenceCategory
  country_scope: CountryScope
  language: string
  source_language: string | null
  title: string
  summary: string
  original_title: string | null
  original_summary: string | null
  translation_status: TranslationStatus
  translation_provider: string | null
  observed_at: IsoDateTimeString
  published_at: IsoDateTimeString | null
  source_url: string
  packet_targets: PacketBucket[]
  spillover_channels: SpilloverChannel[]
  source_quality_score: number
  importance_score: number
  metadata: Record<string, unknown>
}

export interface Snapshot {
  snapshot_id: string
  session_id: string
  built_at: IsoDateTimeString
  evidence_items: Evidence[]
  packets: Packet[]
  packet_sufficiency: Partial<Record<PacketBucket, PacketSufficiency>>
  translation_failure_ids: string[]
  metadata: Record<string, unknown>
  _collected_at?: IsoDateTimeString
  _preparation_metadata?: Record<string, unknown>
}

export type SnapshotCoverageStatus = 'verified' | 'provisional' | 'unsupported' | 'missing'
export type SnapshotRelationshipCategory =
  | 'alliance_cooperation'
  | 'hostility_war'
  | 'tension_conflict'
  | 'economy_trade'
  | 'competition'

export interface SnapshotMacroItem {
  evidence_id: string
  semantic_key: string | null
  title: string
  value: string
  summary: string
  source: string
  source_family: string
  source_url: string
  observed_at: IsoDateTimeString
  category: EvidenceCategory
  coverage_status: SnapshotCoverageStatus
}

export interface SnapshotCountrySection {
  country_scope: CountryScope
  country_name: string
  coverage_status: SnapshotCoverageStatus
  coverage_label: string
  coverage_notes: string[]
  macro_item_count: number
  headline_count: number
  last_observed_at: IsoDateTimeString | null
  items: SnapshotMacroItem[]
}

export interface SnapshotHeadline {
  evidence_id: string
  title: string
  summary: string
  source: string
  source_url: string
  country_scope: CountryScope
  country_name: string
  observed_at: IsoDateTimeString
  age: string
  coverage_status: SnapshotCoverageStatus
}

export interface SnapshotRelationship {
  relationship_id: string
  category: SnapshotRelationshipCategory
  label: string
  countries: CountryScope[]
  country_names: string[]
  channels: string[]
  summary: string
  evidence_refs: string[]
  source_urls: string[]
  coverage_status: SnapshotCoverageStatus
}

export interface SnapshotFreshnessItem {
  key: string
  title: string
  age: string
  status: 'fresh' | 'recent' | 'stale'
}

export interface SnapshotFreshnessReport {
  overall_status: 'fresh' | 'recent' | 'stale' | 'unknown'
  latest_observed_at: IsoDateTimeString | null
  items: SnapshotFreshnessItem[]
}

export interface SnapshotCoverageCountry {
  country_scope: CountryScope
  country_name: string
  status: SnapshotCoverageStatus
  notes: string[]
}

export interface SnapshotCoverageReport {
  overall_status: 'verified' | 'provisional' | 'missing'
  countries: SnapshotCoverageCountry[]
  packet_status: Record<string, boolean>
  missing_countries: CountryScope[]
}

export interface SnapshotSourceHealth {
  component_type: string
  component_id: string
  status: 'healthy' | 'degraded' | 'failed' | 'disabled' | 'provisional'
  reason_code: string | null
  retryable: boolean
  checked_at: IsoDateTimeString
  success_count: number
  failure_count: number
  evidence_count: number
}

export interface SnapshotSummary {
  generated_at: IsoDateTimeString
  snapshot_id: string
  built_at: IsoDateTimeString
  total_evidence: number
  countries: SnapshotCountrySection[]
  country_sections: SnapshotCountrySection[]
  headlines: SnapshotHeadline[]
  relationships: SnapshotRelationship[]
  freshness: SnapshotFreshnessReport
  coverage: SnapshotCoverageReport
  source_health?: SnapshotSourceHealth[]
  export_text: string
}

export interface RunSessionRequest {
  snapshot?: Snapshot | null
  attack_budget?: number
}

export interface PrepareSessionRequest {
  data_mode?: DataMode
  debate_mode?: DebateMode
}

export interface PrepareSessionResponse {
  session: Session
  snapshot: Snapshot
}

export interface EventEnvelope {
  event_id: string
  sequence: number
  event_type: string
  session_id: string
  room_id: string
  status: SessionStatus
  timestamp: IsoDateTimeString
  round_name: string | null
  artifact_refs: string[]
  message: string | null
  retry_ms: number | null
}

export interface RunSessionResponse {
  session: Session
  artifact_refs: string[]
  events: EventEnvelope[]
}

export interface AnalystRunRequest {
  data_mode?: DataMode
  debate_mode?: DebateMode
  session_id?: string | null
  max_rounds?: number
}

export interface FinalReport {
  session_id: string
  title: string
  executive_summary: string
  current_situation?: string
  macro_section: string
  rates_section?: string
  market_moves_section?: string
  geopolitical_section: string
  evidence_section?: string
  critic_section: string
  scenario_section?: string
  event_watch_section?: string
  market_implications: string[]
  top_risks: string[]
  watch_items: string[]
  scenarios?: string[]
  upcoming_events?: string[]
  evidence_refs: string[]
  generation_mode: string
  provider?: string | null
  model?: string | null
}

export interface AnalystRunResponse {
  session: Session
  artifact_refs: string[]
  final_report: FinalReport
  debate_rounds: number
  final_round_index: number
  stopped_reason: string
}

export interface RegimeBrief {
  brief_id: string
  session_id: string
  summary: string
  regime_label: string
  key_drivers: string[]
  evidence_ids: string[]
  spillover_summary: string
}

export interface Claim {
  claim_id: string
  session_id: string
  manager_id: RoleId
  country_scope: CountryScope
  asset_scope: AssetScope
  thesis: string
  stance: Stance
  confidence: number
  support_evidence_ids: string[]
  expected_counterarguments: string[]
  required_packets_present: boolean
  us_spillover_reasoning: string | null
}

export interface ChallengeAssignment {
  assignment_id: string
  target_claim_id: string
  attacker_manager_id: RoleId
  target_manager_id: RoleId
  challenge_priority: number
  required_attack_angle: string | null
}

export interface Attack {
  attack_id: string
  attacker_manager_id: RoleId
  target_claim_id: string
  attack_type: string
  attack_text: string
  evidence_ids: string[]
  severity: number
}

export interface Rebuttal {
  rebuttal_id: string
  target_claim_id: string
  rebuttal_text: string
  evidence_ids: string[]
  revised_confidence: number
  resulting_action: ClaimAction
  child_claim_ids: string[]
}

export interface RiskReview {
  review_id: string
  session_id: string
  top_portfolio_risks: string[]
  top_breakpoints: string[]
  top_correlation_shocks: string[]
  top_liquidity_or_funding_risks: string[]
  top_policy_surprise_risks: string[]
  guardrail_notes: string[]
}

export interface Verdict {
  verdict_id: string
  claim_id: string
  verdict: VerdictOutcome
  rationale: string
  evidence_ids: string[]
}

export interface ClaimSurvival {
  claim_id: string
  surviving: boolean
  final_action: ClaimAction
  verdict: VerdictOutcome | null
}

export interface DebateMessage {
  id: string
  session_id: string
  turn_index: number
  role: RoleId
  phase: RuntimePhase
  text: string
  evidence_refs: string[]
  short_data_used_note: string
}

export interface DebateTrace {
  session_id: string
  messages: DebateMessage[]
}

export interface HouseView {
  session_id: string
  us_view: string
  kr_view: string
  spillover_interpretation: string
  dissent: string[]
}

export interface HouseReport {
  title: string
  summary: string
  us_view: string
  kr_view: string
  spillover_interpretation: string
  final_call: string
  confidence: number
  dissent: string[]
  evidence_refs: string[]
  consequence_ids: string[]
  macro_summary?: string
  geopolitical_issue_summary?: string
  debate_summary?: string
  analyst_run_summaries?: FinalCallAnalystRun[]
  generation_mode?: string
  provenance?: FinalCallBriefProvenance | null
  final_call_brief?: FinalCallBrief | null
}


export interface LinkedEvidenceCard {
  evidence_id: string
  title: string
  provider: string
  source_family: string
  observed_at: IsoDateTimeString
  published_at: IsoDateTimeString | null
  country_scope: CountryScope | string
  country_name: string
  url: string
  freshness: string
  summary: string
}

export interface CountryAnalystBrief {
  country_code: CountryScope | string
  country_name: string
  analyst_label: string
  visibility: 'visible' | 'hidden' | 'degraded' | string
  degraded: boolean
  degraded_reason: string | null
  summary: string
  evidence_refs: string[]
  evidence_cards: LinkedEvidenceCard[]
}

export interface FinalCallAnalystRun {
  id?: string | null
  analyst_id?: string | null
  label?: string | null
  role?: RoleId | string | null
  phase?: RuntimePhase | string | null
  status?: string | null
  mode?: string | null
  provider?: string | null
  model?: string | null
  summary?: string | null
  thesis?: string | null
  evidence_refs?: string[]
  evidence_ids?: string[]
  message_id?: string | null
  message_ids?: string[]
  source_ids?: string[]
}

export interface FinalCallBriefProvenance {
  generation_mode?: string | null
  mode?: string | null
  source?: string | null
  model?: string | null
  evidence_ids?: string[]
  generated_by_stage?: Record<string, string | null> | string | null
  source_ids?: string[]
  source_claim_ids?: string[]
  source_report_ids?: string[]
  source_evidence_ids?: string[]
  source_message_ids?: string[]
  source_consequence_ids?: string[]
  degraded_stages?: string[]
  llm_active_stages?: string[]
  llm_degraded_stages?: string[]
  degraded_reason?: string | null
  provider_by_stage?: Record<string, string | null>
  llm_provider_by_stage?: Record<string, string | null>
  model_by_stage?: Record<string, string | null>
  llm_model_by_stage?: Record<string, string | null>
  providers?: Record<string, string | null>
  models?: Record<string, string | null>
  [key: string]: JsonValue | undefined
}

export interface FinalCallBrief {
  final_call?: string | null
  macro_summary?: string | null
  geopolitical_summary?: string | null
  debate_summary?: string | null
  generation_mode?: string | null
  us_implication?: string | null
  kr_implication?: string | null
  top_risks?: string[]
  evidence_cards?: LinkedEvidenceCard[]
  country_analysts?: CountryAnalystBrief[]
  analyst_runs?: FinalCallAnalystRun[]
  provenance?: FinalCallBriefProvenance | null
}

export interface DebateConsequenceItem {
  id: string
  type: string
  label: string
  summary: string
  message_ids: string[]
  claim_ids: string[]
  evidence_refs: string[]
  affected_countries: string[]
}

export interface DebateConsequenceTrace {
  items: DebateConsequenceItem[]
}

export interface GeoNode {
  country_code: string
  country_name: string
  region: string
  latitude: number
  longitude: number
  weight: number
  summary: string
  evidence_refs: string[]
  message_ids: string[]
  top_channels: string[]
}

export interface GeoArc {
  id: string
  source_country_code: string
  target_country_code: string
  relation_type: string
  relationship_category?: SnapshotRelationshipCategory | string
  channels?: string[]
  intensity: number
  summary: string
  evidence_refs: string[]
  source_urls?: string[]
  message_ids: string[]
}

export interface GeoRelationships {
  nodes: GeoNode[]
  arcs: GeoArc[]
}

export interface CoverageSummary {
  countries_covered: string[]
  packet_status: Record<string, boolean>
  missing_regions: string[]
  last_updated_at: IsoDateTimeString
}

export interface CountryBrief {
  country_code: string
  country_name: string
  region: string
  summary: string
  tags: string[]
  evidence_refs: string[]
  consequence_ids: string[]
  message_ids: string[]
  visibility?: string
  degraded?: boolean
  degraded_reason?: string | null
  evidence_cards?: LinkedEvidenceCard[]
}

export interface DeltaItem {
  aspect: string
  summary: string
  changed: boolean
}

export interface ArtifactsBundle {
  evidence: Evidence[]
  regime_brief: RegimeBrief | null
  claims: Claim[]
  challenge_assignments: ChallengeAssignment[]
  attacks: Attack[]
  rebuttals: Rebuttal[]
  risk_review: RiskReview | null
  verdicts: Verdict[]
  claim_survival: ClaimSurvival[]
  debate_trace: DebateTrace
  house_view: HouseView
  delta: DeltaItem[]
  house_report?: HouseReport | null
  final_call?: FinalCallBrief | null
  final_report?: FinalReport | null
  summary_markdown?: string | null
  debate_consequence_trace?: DebateConsequenceTrace | null
  geo_relationships?: GeoRelationships | null
  coverage?: CoverageSummary | null
  country_briefs?: CountryBrief[] | null
}
