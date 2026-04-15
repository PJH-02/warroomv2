import type {
  ArtifactsBundle,
  DebateMessage,
  Evidence,
  SpilloverChannel,
} from '../contracts/index.js'

export type GlobeNodeId = 'us' | 'kr' | 'global'

export type GlobeNode = {
  id: GlobeNodeId
  label: string
  latitude: number
  longitude: number
  summary: string
  evidenceIds: string[]
  evidenceCount: number
  averageImportance: number
  topEvidenceTitle: string
  channels: SpilloverChannel[]
  linkedMessages: DebateMessage[]
}

export type GlobeArc = {
  id: string
  sourceId: GlobeNodeId
  targetId: GlobeNodeId
  label: string
  summary: string
  intensity: number
  channels: SpilloverChannel[]
  evidenceIds: string[]
  linkedMessages: DebateMessage[]
}

export type GlobeViewModel = {
  nodes: GlobeNode[]
  arcs: GlobeArc[]
}

type NodeSeed = {
  id: GlobeNodeId
  label: string
  latitude: number
  longitude: number
  summary: (bundle: ArtifactsBundle | null) => string
}

const NODE_SEEDS: NodeSeed[] = [
  {
    id: 'us',
    label: 'United States',
    latitude: 38,
    longitude: -97,
    summary: (bundle) =>
      bundle?.house_view?.us_view ?? 'U.S. conclusion populates after the house-view report is ready.',
  },
  {
    id: 'kr',
    label: 'South Korea',
    latitude: 36,
    longitude: 128,
    summary: (bundle) =>
      bundle?.house_view?.kr_view ??
      'Korea summary populates after the committee finishes the final synthesis.',
  },
  {
    id: 'global',
    label: 'Global Spillover',
    latitude: 16,
    longitude: 18,
    summary: (bundle) =>
      bundle?.house_view?.spillover_interpretation ??
      'Global spillover interpretation appears after the frozen evidence is synthesized.',
  },
]

type ArcSeed = {
  id: string
  sourceId: GlobeNodeId
  targetId: GlobeNodeId
  label: string
  summary: string
}

const ARC_SEEDS: ArcSeed[] = [
  {
    id: 'us-kr',
    sourceId: 'us',
    targetId: 'kr',
    label: 'U.S. → Korea consequence path',
    summary: 'Tracks how U.S. macro signals propagate into Korea through the active spillover channels.',
  },
  {
    id: 'us-global',
    sourceId: 'us',
    targetId: 'global',
    label: 'U.S. → global transmission',
    summary: 'Shows which U.S. signals are driving the current global spillover layer.',
  },
  {
    id: 'kr-global',
    sourceId: 'kr',
    targetId: 'global',
    label: 'Korea ↔ global sensitivity',
    summary: 'Surfaces the channels where Korea remains most exposed to the shared global regime.',
  },
]

export function buildGlobeViewModel(bundle: ArtifactsBundle | null): GlobeViewModel {
  const evidence = bundle?.evidence ?? []
  const messages = bundle?.debate_trace?.messages ?? []
  const globalEvidence = evidence.filter((item) => item.country_scope === 'global')

  const nodes = NODE_SEEDS.map((seed) => {
    const nodeEvidence = evidence.filter((item) => item.country_scope === seed.id)
    const topEvidence = [...nodeEvidence].sort(
      (left, right) => right.importance_score - left.importance_score,
    )[0]

    return {
      id: seed.id,
      label: seed.label,
      latitude: seed.latitude,
      longitude: seed.longitude,
      summary: seed.summary(bundle),
      evidenceIds: nodeEvidence.map((item) => item.evidence_id),
      evidenceCount: nodeEvidence.length,
      averageImportance: average(nodeEvidence.map((item) => item.importance_score)),
      topEvidenceTitle: topEvidence?.title ?? 'No frozen evidence yet',
      channels: uniqueChannels(nodeEvidence),
      linkedMessages: findLinkedMessages(messages, nodeEvidence.map((item) => item.evidence_id)),
    } satisfies GlobeNode
  })

  const nodesById = new Map(nodes.map((node) => [node.id, node]))

  const arcs = ARC_SEEDS.map((seed) => {
    const sourceNode = nodesById.get(seed.sourceId)
    const targetNode = nodesById.get(seed.targetId)
    const relevantEvidence = gatherArcEvidence(seed.sourceId, seed.targetId, evidence, globalEvidence)
    const evidenceIds = relevantEvidence.map((item) => item.evidence_id)
    const channels = uniqueChannels(relevantEvidence)
    const linkedMessages = findLinkedMessages(messages, evidenceIds)
    const nodeImportance = average(
      [sourceNode?.averageImportance ?? 0, targetNode?.averageImportance ?? 0].filter(Boolean),
    )

    return {
      id: seed.id,
      sourceId: seed.sourceId,
      targetId: seed.targetId,
      label: seed.label,
      summary: seed.summary,
      intensity: clamp01(nodeImportance + channels.length * 0.08),
      channels,
      evidenceIds,
      linkedMessages,
    } satisfies GlobeArc
  })

  return { nodes, arcs }
}

function gatherArcEvidence(
  sourceId: GlobeNodeId,
  targetId: GlobeNodeId,
  evidence: Evidence[],
  globalEvidence: Evidence[],
): Evidence[] {
  const localEvidence = evidence.filter(
    (item) => item.country_scope === sourceId || item.country_scope === targetId,
  )
  if (sourceId === 'global' || targetId === 'global') {
    return dedupeEvidence([...localEvidence, ...globalEvidence])
  }
  return dedupeEvidence([...localEvidence, ...globalEvidence])
}

function dedupeEvidence(items: Evidence[]): Evidence[] {
  return [...new Map(items.map((item) => [item.evidence_id, item])).values()]
}

function findLinkedMessages(messages: DebateMessage[], evidenceIds: string[]): DebateMessage[] {
  if (evidenceIds.length === 0) {
    return []
  }
  const evidenceSet = new Set(evidenceIds)
  return messages.filter((message) => message.evidence_refs.some((ref) => evidenceSet.has(ref)))
}

function uniqueChannels(items: Evidence[]): SpilloverChannel[] {
  return [...new Set(items.flatMap((item) => item.spillover_channels))]
}

function average(values: number[]): number {
  if (values.length === 0) {
    return 0
  }
  return values.reduce((total, value) => total + value, 0) / values.length
}

function clamp01(value: number): number {
  return Math.max(0, Math.min(1, value))
}
