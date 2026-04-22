import type {
  ArtifactsBundle,
  Claim,
  CountryBrief,
  CoverageSummary,
  DebateConsequenceTrace,
  DebateTrace,
  Evidence,
  GeoRelationships,
  HouseReport,
  HouseView,
  Packet,
  PacketBucket,
  PacketSufficiency,
  RunSessionResponse,
  Session,
  Snapshot,
  SnapshotSummary,
} from '../contracts/index.js'

export const fixtureTimestamp = '2026-04-10T00:00:00Z'
export const fixtureSessionId = 'fixture-session'
export const fixtureRoomId = 'room-a'

export const fixtureSession: Session = {
  session_id: fixtureSessionId,
  room_id: fixtureRoomId,
  status: 'created',
  created_at: fixtureTimestamp,
  started_at: null,
  completed_at: null,
  snapshot_id: null,
  metadata: { trigger: 'manual', data_mode: 'demo', debate_mode: 'deterministic' },
}

const packetBuckets: PacketBucket[] = ['US_PACKET', 'KR_PACKET', 'GLOBAL_SPILLOVER_PACKET']

export const fixtureEvidence: Evidence[] = [
  evidence('us-rates', 'US_PACKET', 'us', 'U.S. rates evidence', 0.91),
  evidence('us-dollar', 'US_PACKET', 'us', 'U.S. dollar evidence', 0.89, ['usd']),
  evidence('kr-exports', 'KR_PACKET', 'kr', 'Korea exports evidence', 0.87, ['exports']),
  evidence('kr-fx', 'KR_PACKET', 'kr', 'Korea FX evidence', 0.86, ['usd']),
  evidence('spillover-rates', 'GLOBAL_SPILLOVER_PACKET', 'global', 'Rates spillover evidence', 0.88, [
    'rates',
  ]),
  evidence('spillover-usd', 'GLOBAL_SPILLOVER_PACKET', 'global', 'USD spillover evidence', 0.85, [
    'usd',
  ]),
]

export const fixtureSnapshot: Snapshot = {
  snapshot_id: `${fixtureSessionId}:snapshot`,
  session_id: fixtureSessionId,
  built_at: fixtureTimestamp,
  evidence_items: fixtureEvidence,
  packets: packetBuckets.map((bucket): Packet => ({
    packet_id: `${fixtureSessionId}:snapshot:${bucket}`,
    session_id: fixtureSessionId,
    snapshot_id: `${fixtureSessionId}:snapshot`,
    bucket,
    evidence_ids: fixtureEvidence
      .filter((item) => item.packet_targets.includes(bucket))
      .map((item) => item.evidence_id),
    generated_at: fixtureTimestamp,
  })),
  packet_sufficiency: Object.fromEntries(
    packetBuckets.map((bucket): [PacketBucket, PacketSufficiency] => [
      bucket,
      {
        bucket,
        is_sufficient: true,
        missing_requirements: [],
        coverage: {
          official_or_release_items: 2,
          market_proxy_items: 0,
          total_items: 2,
          spillover_channels: ['rates', 'usd'],
          required_series_present: [],
        },
      },
    ]),
  ),
  translation_failure_ids: [],
  metadata: { fixture: true },
}

export const fixtureSnapshotSummary: SnapshotSummary = {
  generated_at: fixtureTimestamp,
  snapshot_id: fixtureSnapshot.snapshot_id,
  built_at: fixtureSnapshot.built_at,
  total_evidence: fixtureEvidence.length,
  countries: [
    {
      country_scope: 'us',
      country_name: 'United States',
      coverage_status: 'verified',
      coverage_label: 'Verified',
      coverage_notes: [],
      macro_item_count: 2,
      headline_count: 0,
      last_observed_at: fixtureTimestamp,
      items: [
        {
          evidence_id: 'us-rates',
          semantic_key: 'us-rates',
          title: 'U.S. rates evidence',
          value: '1.0',
          summary: 'U.S. rates evidence summary',
          source: 'backend-demo-fixture',
          source_family: 'fixture',
          source_url: 'https://example.com/us-rates',
          observed_at: fixtureTimestamp,
          category: 'macro_series',
          coverage_status: 'verified',
        },
      ],
    },
    {
      country_scope: 'kr',
      country_name: 'South Korea',
      coverage_status: 'provisional',
      coverage_label: 'Provisional',
      coverage_notes: ['placeholder provider id: KOSIS_EXPORTS_TOTAL_TO_VERIFY'],
      macro_item_count: 1,
      headline_count: 0,
      last_observed_at: fixtureTimestamp,
      items: [
        {
          evidence_id: 'kr-exports',
          semantic_key: 'kr-exports',
          title: 'Korea exports evidence',
          value: '1.0',
          summary: 'Korea exports evidence summary',
          source: 'KOSIS',
          source_family: 'kosis',
          source_url: 'https://example.com/kr-exports',
          observed_at: fixtureTimestamp,
          category: 'macro_series',
          coverage_status: 'provisional',
        },
      ],
    },
    {
      country_scope: 'eu',
      country_name: 'Eurozone',
      coverage_status: 'missing',
      coverage_label: 'Missing',
      coverage_notes: [],
      macro_item_count: 0,
      headline_count: 0,
      last_observed_at: null,
      items: [],
    },
    {
      country_scope: 'jp',
      country_name: 'Japan',
      coverage_status: 'missing',
      coverage_label: 'Missing',
      coverage_notes: [],
      macro_item_count: 0,
      headline_count: 0,
      last_observed_at: null,
      items: [],
    },
    {
      country_scope: 'cn',
      country_name: 'China',
      coverage_status: 'missing',
      coverage_label: 'Missing',
      coverage_notes: [],
      macro_item_count: 0,
      headline_count: 0,
      last_observed_at: null,
      items: [],
    },
    {
      country_scope: 'global',
      country_name: 'Global',
      coverage_status: 'verified',
      coverage_label: 'Verified',
      coverage_notes: [],
      macro_item_count: 0,
      headline_count: 1,
      last_observed_at: fixtureTimestamp,
      items: [],
    },
  ],
  country_sections: [],
  headlines: [
    {
      evidence_id: 'headline-1',
      title: 'Global spillover headline',
      summary: 'Spillover headline summary',
      source: 'Reuters',
      source_url: 'https://example.com/headline',
      country_scope: 'global',
      country_name: 'Global',
      observed_at: fixtureTimestamp,
      age: '1h ago',
      coverage_status: 'verified',
    },
  ],
  relationships: [
    {
      relationship_id: 'us-kr-economy-trade',
      category: 'economy_trade',
      label: 'Economy / Trade',
      countries: ['us', 'kr'],
      country_names: ['United States', 'South Korea'],
      channels: ['usd', 'exports'],
      summary: 'United States and South Korea share economy / trade signals.',
      evidence_refs: ['us-dollar', 'kr-exports'],
      source_urls: ['https://example.com/us-dollar', 'https://example.com/kr-exports'],
      coverage_status: 'provisional',
    },
  ],
  freshness: {
    overall_status: 'fresh',
    latest_observed_at: fixtureTimestamp,
    items: [
      { key: 'us-rates', title: 'U.S. rates evidence', age: '1h ago', status: 'fresh' },
    ],
  },
  coverage: {
    overall_status: 'provisional',
    countries: [
      { country_scope: 'us', country_name: 'United States', status: 'verified', notes: [] },
      { country_scope: 'kr', country_name: 'South Korea', status: 'provisional', notes: ['placeholder provider id: KOSIS_EXPORTS_TOTAL_TO_VERIFY'] },
      { country_scope: 'eu', country_name: 'Eurozone', status: 'missing', notes: [] },
      { country_scope: 'jp', country_name: 'Japan', status: 'missing', notes: [] },
      { country_scope: 'cn', country_name: 'China', status: 'missing', notes: [] },
      { country_scope: 'global', country_name: 'Global', status: 'verified', notes: [] },
    ],
    packet_status: { US_PACKET: true, KR_PACKET: true, GLOBAL_SPILLOVER_PACKET: true },
    missing_countries: ['eu', 'jp', 'cn'],
  },
  export_text: 'Fixture export text',
}
fixtureSnapshotSummary.country_sections = fixtureSnapshotSummary.countries

export const fixtureSnapshotExportText = fixtureSnapshotSummary.export_text

export const fixtureClaims: Claim[] = [
  {
    claim_id: 'claim-us-rates',
    session_id: fixtureSessionId,
    manager_id: 'us_rates_manager',
    country_scope: 'us',
    asset_scope: 'us_rates',
    thesis: 'U.S. rates stay range-bound while the committee validates inflation evidence.',
    stance: 'neutral',
    confidence: 0.72,
    support_evidence_ids: ['us-rates', 'us-dollar'],
    expected_counterarguments: ['A growth shock could move duration faster than expected.'],
    required_packets_present: true,
    us_spillover_reasoning: null,
  },
  {
    claim_id: 'claim-kr-fx',
    session_id: fixtureSessionId,
    manager_id: 'korea_rates_fx_manager',
    country_scope: 'kr',
    asset_scope: 'kr_rates_fx',
    thesis: 'Korea FX remains sensitive to U.S. dollar and export spillover evidence.',
    stance: 'neutral',
    confidence: 0.68,
    support_evidence_ids: ['kr-fx', 'spillover-usd'],
    expected_counterarguments: ['Local policy support could offset dollar pressure.'],
    required_packets_present: true,
    us_spillover_reasoning: 'U.S. dollar strength affects KRW funding and exporter margins.',
  },
]

export const fixtureDebateTrace: DebateTrace = {
  session_id: fixtureSessionId,
  messages: [
    {
      id: `${fixtureSessionId}:turn-0`,
      session_id: fixtureSessionId,
      turn_index: 0,
      role: 'macro_regime_analyst',
      phase: 'macro_pre_read',
      text: 'Pre-read uses frozen U.S., Korea, and spillover packets before debate.',
      evidence_refs: ['us-rates', 'kr-fx', 'spillover-usd'],
      short_data_used_note: 'Used frozen snapshot refs for the macro pre-read.',
    },
    {
      id: `${fixtureSessionId}:turn-1`,
      session_id: fixtureSessionId,
      turn_index: 1,
      role: 'us_rates_manager',
      phase: 'opening_claims',
      text: fixtureClaims[0].thesis,
      evidence_refs: fixtureClaims[0].support_evidence_ids,
      short_data_used_note: 'Used cited support evidence from role-targeted packets.',
    },
    {
      id: `${fixtureSessionId}:turn-2`,
      session_id: fixtureSessionId,
      turn_index: 2,
      role: 'portfolio_manager',
      phase: 'pm_synthesis',
      text: 'Final House View preserves dissent and spillover interpretation.',
      evidence_refs: ['spillover-usd'],
      short_data_used_note: 'Used surviving claims, dissent, risk review, and regime brief.',
    },
  ],
}

export const fixtureHouseView: HouseView = {
  session_id: fixtureSessionId,
  us_view: 'U.S. base case: keep risk balanced while rates evidence stays mixed.',
  kr_view: 'Korea base case: watch exports and KRW sensitivity to dollar spillovers.',
  spillover_interpretation: 'Spillover risk is centered on rates and USD transmission.',
  dissent: ['Growth-tech manager prefers a more defensive stance until yields confirm.'],
}

export const fixtureHouseReport: HouseReport = {
  title: 'House View First Report',
  summary:
    'U.S. and Korea views stay linked through rates, exports, and USD spillover channels.',
  us_view: fixtureHouseView.us_view,
  kr_view: fixtureHouseView.kr_view,
  spillover_interpretation: fixtureHouseView.spillover_interpretation,
  final_call: '2 surviving claims anchor the house stance; 3 trusted packets cleared sufficiency checks',
  confidence: 0.7,
  dissent: fixtureHouseView.dissent,
  evidence_refs: ['us-rates', 'kr-fx', 'spillover-usd'],
  consequence_ids: ['consequence:claim-us-rates', 'consequence:claim-kr-fx'],
}

export const fixtureDebateConsequenceTrace: DebateConsequenceTrace = {
  items: [
    {
      id: 'consequence:claim-us-rates',
      type: 'claim_support',
      label: 'US · us rates',
      summary: 'survived with action keep; verdict=accepted.',
      message_ids: [`${fixtureSessionId}:turn-1`],
      claim_ids: ['claim-us-rates'],
      evidence_refs: ['us-rates', 'us-dollar'],
      affected_countries: ['us'],
    },
    {
      id: 'consequence:claim-kr-fx',
      type: 'claim_shift',
      label: 'KR · kr rates fx',
      summary: 'survived with action reduce_confidence; verdict=weakened.',
      message_ids: [`${fixtureSessionId}:turn-2`],
      claim_ids: ['claim-kr-fx'],
      evidence_refs: ['kr-fx', 'spillover-usd'],
      affected_countries: ['kr'],
    },
  ],
}

export const fixtureGeoRelationships: GeoRelationships = {
  nodes: [
    {
      country_code: 'us',
      country_name: 'United States',
      region: 'North America',
      latitude: 38,
      longitude: -97,
      weight: 0.82,
      summary: 'survived with action keep; verdict=accepted.',
      evidence_refs: ['us-rates', 'us-dollar'],
      message_ids: [`${fixtureSessionId}:turn-0`, `${fixtureSessionId}:turn-1`],
      top_channels: ['usd'],
    },
    {
      country_code: 'kr',
      country_name: 'South Korea',
      region: 'East Asia',
      latitude: 36.2,
      longitude: 127.8,
      weight: 0.79,
      summary: 'survived with action reduce_confidence; verdict=weakened.',
      evidence_refs: ['kr-exports', 'kr-fx'],
      message_ids: [`${fixtureSessionId}:turn-0`, `${fixtureSessionId}:turn-2`],
      top_channels: ['exports', 'usd'],
    },
  ],
  arcs: [
    {
      id: 'arc:us:kr:currency',
      source_country_code: 'us',
      target_country_code: 'kr',
      relation_type: 'currency',
      intensity: 0.72,
      summary: 'Currency link carries usd evidence.',
      evidence_refs: ['spillover-usd', 'kr-fx'],
      message_ids: [`${fixtureSessionId}:turn-0`, `${fixtureSessionId}:turn-2`],
    },
  ],
}

export const fixtureCoverage: CoverageSummary = {
  countries_covered: ['global', 'kr', 'us'],
  packet_status: {
    US_PACKET: true,
    KR_PACKET: true,
    GLOBAL_SPILLOVER_PACKET: true,
  },
  missing_regions: [],
  last_updated_at: fixtureTimestamp,
}

export const fixtureCountryBriefs: CountryBrief[] = [
  {
    country_code: 'us',
    country_name: 'United States',
    region: 'North America',
    summary: 'survived with action keep; verdict=accepted. Top refs: U.S. rates evidence; U.S. dollar evidence',
    tags: ['usd'],
    evidence_refs: ['us-rates', 'us-dollar'],
    consequence_ids: ['consequence:claim-us-rates'],
    message_ids: [`${fixtureSessionId}:turn-0`, `${fixtureSessionId}:turn-1`],
  },
  {
    country_code: 'kr',
    country_name: 'South Korea',
    region: 'East Asia',
    summary: 'survived with action reduce_confidence; verdict=weakened. Top refs: Korea exports evidence; Korea FX evidence',
    tags: ['exports', 'usd'],
    evidence_refs: ['kr-exports', 'kr-fx'],
    consequence_ids: ['consequence:claim-kr-fx'],
    message_ids: [`${fixtureSessionId}:turn-0`, `${fixtureSessionId}:turn-2`],
  },
]

export const fixtureArtifactsBundle: ArtifactsBundle = {
  evidence: fixtureEvidence,
  regime_brief: {
    brief_id: 'brief-a',
    session_id: fixtureSessionId,
    summary: 'Macro pre-read summary for fixture data.',
    regime_label: 'mixed_growth_inflation',
    key_drivers: ['rates', 'exports', 'usd'],
    evidence_ids: ['us-rates', 'kr-exports', 'spillover-usd'],
    spillover_summary: 'U.S. rates and USD remain the key spillover channels.',
  },
  claims: fixtureClaims,
  challenge_assignments: [
    {
      assignment_id: 'assignment-a',
      target_claim_id: 'claim-kr-fx',
      attacker_manager_id: 'us_rates_manager',
      target_manager_id: 'korea_rates_fx_manager',
      challenge_priority: 0.8,
      required_attack_angle: 'USD spillover sensitivity',
    },
  ],
  attacks: [
    {
      attack_id: 'attack-a',
      attacker_manager_id: 'us_rates_manager',
      target_claim_id: 'claim-kr-fx',
      attack_type: 'spillover_stress',
      attack_text: 'KRW sensitivity may be understated if dollar pressure persists.',
      evidence_ids: ['spillover-usd'],
      severity: 0.7,
    },
  ],
  rebuttals: [
    {
      rebuttal_id: 'rebuttal-a',
      target_claim_id: 'claim-kr-fx',
      rebuttal_text: 'Export evidence keeps the original claim but lowers confidence.',
      evidence_ids: ['kr-exports'],
      revised_confidence: 0.61,
      resulting_action: 'reduce_confidence',
      child_claim_ids: [],
    },
  ],
  risk_review: {
    review_id: 'risk-a',
    session_id: fixtureSessionId,
    top_portfolio_risks: ['Rates shock', 'USD funding stress'],
    top_breakpoints: ['USD breaks recent range'],
    top_correlation_shocks: ['Equity/rates correlation flips positive'],
    top_liquidity_or_funding_risks: ['KRW funding basis widens'],
    top_policy_surprise_risks: ['Fed reprices terminal rate'],
    guardrail_notes: ['No evidence outside frozen snapshot used.'],
  },
  verdicts: [
    {
      verdict_id: 'verdict-a',
      claim_id: 'claim-kr-fx',
      verdict: 'weakened',
      rationale: 'Claim survives but needs lower confidence after USD spillover attack.',
      evidence_ids: ['kr-fx', 'spillover-usd'],
    },
  ],
  claim_survival: [
    { claim_id: 'claim-us-rates', surviving: true, final_action: 'keep', verdict: 'accepted' },
    {
      claim_id: 'claim-kr-fx',
      surviving: true,
      final_action: 'reduce_confidence',
      verdict: 'weakened',
    },
  ],
  debate_trace: fixtureDebateTrace,
  house_view: fixtureHouseView,
  delta: [],
  house_report: fixtureHouseReport,
  debate_consequence_trace: fixtureDebateConsequenceTrace,
  geo_relationships: fixtureGeoRelationships,
  coverage: fixtureCoverage,
  country_briefs: fixtureCountryBriefs,
}

export const fixtureRunSessionResponse: RunSessionResponse = {
  session: {
    ...fixtureSession,
    status: 'completed',
    started_at: fixtureTimestamp,
    completed_at: fixtureTimestamp,
    snapshot_id: fixtureSnapshot.snapshot_id,
    metadata: { ...fixtureSession.metadata, workflow: 'phase3_deterministic' },
  },
  artifact_refs: [
    `${fixtureSessionId}/snapshot.json`,
    `${fixtureSessionId}/state.json`,
    `${fixtureSessionId}/house_view.json`,
    `${fixtureSessionId}/claim_survival.json`,
    `${fixtureSessionId}/debate_trace.json`,
    `${fixtureSessionId}/delta.json`,
  ],
  events: ['session_started', 'snapshot_prepared', 'house_report_built', 'session_completed'].map(
    (eventType, index) => ({
      event_id: `${fixtureSessionId}:${index + 1}`,
      sequence: index + 1,
      event_type: eventType,
      session_id: fixtureSessionId,
      room_id: fixtureRoomId,
      status: 'completed',
      timestamp: fixtureTimestamp,
      round_name: index === 0 ? 'session' : null,
      artifact_refs: [],
      message: eventType,
      retry_ms: null,
    }),
  ),
}

function evidence(
  evidenceId: string,
  bucket: PacketBucket,
  countryScope: Evidence['country_scope'],
  title: string,
  importanceScore: number,
  spilloverChannels: Evidence['spillover_channels'] = [],
): Evidence {
  return {
    evidence_id: evidenceId,
    semantic_key: evidenceId,
    provider: 'fixture',
    source_family: 'fixture',
    category: 'macro_series',
    country_scope: countryScope,
    language: 'en',
    source_language: null,
    title,
    summary: `${title} summary`,
    original_title: null,
    original_summary: null,
    translation_status: 'not_needed',
    translation_provider: null,
    observed_at: fixtureTimestamp,
    published_at: null,
    source_url: `https://example.com/${evidenceId}`,
    packet_targets: [bucket],
    spillover_channels: spilloverChannels,
    source_quality_score: 0.8,
    importance_score: importanceScore,
    metadata: {},
  }
}
