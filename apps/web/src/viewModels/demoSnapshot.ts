import type { CountryScope, Evidence, PacketBucket, Snapshot, SpilloverChannel } from '../contracts'

const BASE_OBSERVED_AT = '2026-04-10T00:00:00Z'

export function createDemoSnapshot(sessionId: string): Snapshot {
  const snapshotId = `${sessionId}:snapshot`
  const evidenceItems: Evidence[] = [
    evidence('us-rates', 'US_PACKET', 'us', 'U.S. rates evidence', 0.91, []),
    evidence('us-dollar', 'US_PACKET', 'us', 'U.S. dollar evidence', 0.89, ['usd']),
    evidence('kr-exports', 'KR_PACKET', 'kr', 'Korea exports evidence', 0.87, ['exports']),
    evidence('kr-fx', 'KR_PACKET', 'kr', 'Korea FX evidence', 0.86, ['usd']),
    evidence('spillover-rates', 'GLOBAL_SPILLOVER_PACKET', 'global', 'Rates spillover evidence', 0.88, [
      'rates',
    ]),
    evidence('spillover-usd', 'GLOBAL_SPILLOVER_PACKET', 'global', 'USD spillover evidence', 0.85, [
      'usd',
      'risk_sentiment',
    ]),
  ]
  const buckets: PacketBucket[] = ['US_PACKET', 'KR_PACKET', 'GLOBAL_SPILLOVER_PACKET']

  return {
    snapshot_id: snapshotId,
    session_id: sessionId,
    built_at: BASE_OBSERVED_AT,
    evidence_items: evidenceItems,
    packets: buckets.map((bucket) => ({
      packet_id: `${snapshotId}:${bucket}`,
      session_id: sessionId,
      snapshot_id: snapshotId,
      bucket,
      evidence_ids: evidenceItems
        .filter((item) => item.packet_targets.includes(bucket))
        .map((item) => item.evidence_id),
      generated_at: BASE_OBSERVED_AT,
    })),
    packet_sufficiency: Object.fromEntries(
      buckets.map((bucket) => [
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
    metadata: {
      trigger: 'manual_demo_snapshot',
      note: 'Deterministic local fixture used by the frontend start flow.',
    },
  }
}

function evidence(
  evidenceId: string,
  bucket: PacketBucket,
  countryScope: CountryScope,
  title: string,
  importanceScore: number,
  spilloverChannels: SpilloverChannel[],
): Evidence {
  return {
    evidence_id: evidenceId,
    semantic_key: evidenceId,
    provider: 'frontend-fixture',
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
    observed_at: BASE_OBSERVED_AT,
    published_at: null,
    source_url: `https://example.com/${evidenceId}`,
    packet_targets: [bucket],
    spillover_channels: spilloverChannels,
    source_quality_score: 0.8,
    importance_score: importanceScore,
    metadata: { scope: countryScope },
  }
}
