import type {
  ArtifactsBundle,
  ClaimSurvival,
  CountryBrief,
  CoverageSummary,
  DebateConsequenceItem,
  DebateMessage,
  DeltaItem,
  EventEnvelope,
  Evidence,
  GeoArc,
  GeoNode,
  HouseReport,
  HouseView,
  Session,
  SessionStatus,
} from '../contracts'

export type { SessionStatus }
export type SessionRecord = Session
export type SessionEvent = EventEnvelope
export type EvidenceItem = Evidence
export type ArtifactBundle = ArtifactsBundle
export type { ClaimSurvival, DebateMessage, DeltaItem, HouseReport, HouseView, GeoArc, GeoNode }

export type LatestAnalysis = {
  title: string
  summary: string
  dataUsedNote: string
  evidenceRefs: string[]
}

export type CountryDetail = {
  countryCode: string
  countryName: string
  region: string
  summary: string
  topEvidenceTitle: string
  evidenceRefs: string[]
  consequenceIds: string[]
  messageIds: string[]
  topChannels: string[]
}

export type SessionViewModel = {
  conversation: DebateMessage[]
  latestAnalysis: LatestAnalysis | null
  houseView: HouseView | null
  claimSurvival: ClaimSurvival[]
  delta: DeltaItem[]
  houseReport: HouseReport | null
  consequenceTrace: DebateConsequenceItem[]
  geoNodes: GeoNode[]
  geoArcs: GeoArc[]
  coverage: CoverageSummary | null
  countryDetails: CountryDetail[]
}

export function buildSessionViewModel(bundle: ArtifactBundle | null): SessionViewModel {
  const evidence = bundle?.evidence ?? []
  const conversation = [...(bundle?.debate_trace?.messages ?? [])].sort(
    (left, right) => left.turn_index - right.turn_index,
  )
  const latestMessage = conversation.at(-1)
  const geoNodes = bundle?.geo_relationships?.nodes ?? []
  const consequenceTrace = bundle?.debate_consequence_trace?.items ?? []

  return {
    conversation,
    latestAnalysis: latestMessage
      ? {
          title: `${formatPhaseLabel(latestMessage.phase)} · ${formatRoleLabel(latestMessage.role)}`,
          summary: latestMessage.text,
          dataUsedNote: latestMessage.short_data_used_note,
          evidenceRefs: latestMessage.evidence_refs,
        }
      : null,
    houseView: bundle?.house_view ?? null,
    claimSurvival: bundle?.claim_survival ?? [],
    delta: bundle?.delta ?? [],
    houseReport: bundle?.house_report ?? null,
    consequenceTrace,
    geoNodes,
    geoArcs: bundle?.geo_relationships?.arcs ?? [],
    coverage: bundle?.coverage ?? null,
    countryDetails: buildCountryDetails(
      bundle?.country_briefs ?? null,
      geoNodes,
      consequenceTrace,
      evidence,
    ),
  }
}

export function formatRoleLabel(role: string): string {
  return role
    .split('_')
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

export function formatPhaseLabel(phase: string): string {
  return phase
    .split('_')
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

function buildCountryDetails(
  countryBriefs: CountryBrief[] | null,
  nodes: GeoNode[],
  consequenceTrace: DebateConsequenceItem[],
  evidence: EvidenceItem[],
): CountryDetail[] {
  const evidenceById = new Map(evidence.map((item) => [item.evidence_id, item]))
  const nodeByCountryCode = new Map(nodes.map((node) => [node.country_code, node]))
  if (countryBriefs && countryBriefs.length > 0) {
    return countryBriefs.map((brief) => {
      const topEvidence = brief.evidence_refs
        .map((ref) => evidenceById.get(ref))
        .filter((item): item is EvidenceItem => item != null)
        .sort((left, right) => right.importance_score - left.importance_score)[0]
      const node = nodeByCountryCode.get(brief.country_code)
      return {
        countryCode: brief.country_code,
        countryName: brief.country_name,
        region: brief.region,
        summary: brief.summary,
        topEvidenceTitle: topEvidence?.title ?? 'Trusted evidence available in the frozen snapshot.',
        evidenceRefs: brief.evidence_refs,
        consequenceIds: brief.consequence_ids,
        messageIds: brief.message_ids,
        topChannels: brief.tags.length > 0 ? brief.tags : (node?.top_channels ?? []),
      }
    })
  }
  return nodes.map((node) => {
    const consequences = consequenceTrace.filter((item) =>
      item.affected_countries.includes(node.country_code),
    )
    const topEvidence = node.evidence_refs
      .map((ref) => evidenceById.get(ref))
      .filter((item): item is EvidenceItem => item != null)
      .sort((left, right) => right.importance_score - left.importance_score)[0]
    return {
      countryCode: node.country_code,
      countryName: node.country_name,
      region: node.region,
      summary: node.summary,
      topEvidenceTitle: topEvidence?.title ?? 'Trusted evidence available in the frozen snapshot.',
      evidenceRefs: node.evidence_refs,
      consequenceIds: consequences.map((item) => item.id),
      messageIds: node.message_ids,
      topChannels: node.top_channels,
    }
  })
}
