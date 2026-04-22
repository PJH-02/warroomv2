import type {
  ArtifactsBundle,
  CountryAnalystBrief,
  Evidence,
  FinalCallAnalystRun,
  FinalCallBriefProvenance,
  HouseReport,
  LinkedEvidenceCard,
} from '../contracts/index.js'

export type FinalCallModeTone = 'ai' | 'deterministic' | 'degraded' | 'unknown'

export type FinalCallModeMeta = {
  raw: string | null
  label: string
  tone: FinalCallModeTone
  description: string
}

export type FinalCallSummaryBlock = {
  title: string
  body: string
  sourceLabel: string
  isFallback: boolean
}

export type FinalCallAnalystRunViewModel = {
  id: string
  role: string
  phase: string
  status: string
  mode: FinalCallModeMeta
  provider: string
  model: string
  summary: string
  evidenceRefs: string[]
  messageIds: string[]
  sourceIds: string[]
}

export type FinalCallStageEntry = {
  stage: string
  value: string
}

export type FinalCallProvenanceViewModel = {
  generationMode: FinalCallModeMeta
  generatedByStage: FinalCallStageEntry[]
  providerByStage: FinalCallStageEntry[]
  modelByStage: FinalCallStageEntry[]
  sourceIds: string[]
  degradedStages: string[]
  degradedReason: string | null
  note: string
}

export type FinalCallBriefViewModel = {
  finalCall: string
  macroSummary: FinalCallSummaryBlock
  geopoliticalSummary: FinalCallSummaryBlock
  debateSummary: FinalCallSummaryBlock
  generationMode: string | null
  summaryBlocks: {
    macro: FinalCallSummaryBlock
    geopolitical: FinalCallSummaryBlock
    debate: FinalCallSummaryBlock
  }
  usImplication: string
  krImplication: string
  topRisks: string[]
  evidenceCards: LinkedEvidenceCard[]
  countryAnalysts: CountryAnalystBrief[]
  analystRuns: FinalCallAnalystRunViewModel[]
  analystRunCards: FinalCallAnalystRunViewModel[]
  rawAnalystRuns: FinalCallAnalystRun[]
  provenance: FinalCallProvenanceViewModel
  provenanceDetails: FinalCallProvenanceViewModel
  rawProvenance: FinalCallBriefProvenance | null
  fallbackEvidenceRefs: string[]
  fallbackNotes: string[]
}

function formatRoleLabel(role: string): string {
  return formatSnakeLabel(role)
}

function formatPhaseLabel(phase: string): string {
  return formatSnakeLabel(phase)
}

function formatSnakeLabel(value: string): string {
  return value
    .split('_')
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

const COUNTRY_NAMES: Record<string, string> = {
  us: 'United States',
  kr: 'South Korea',
  eu: 'Eurozone',
  jp: 'Japan',
  cn: 'China',
  global: 'Global',
}

export function buildFinalCallBriefViewModel(
  report: HouseReport | null | undefined,
  bundle: ArtifactsBundle | null,
): FinalCallBriefViewModel | null {
  if (!report) return null
  const evidenceById = new Map((bundle?.evidence ?? []).map((item) => [item.evidence_id, item]))
  const brief = report.final_call_brief ?? null
  const refs = report.evidence_refs.slice(0, 5)
  const finalCall = brief?.final_call ?? report.final_call
  const macroSummary = brief?.macro_summary ?? report.summary
  const geopoliticalSummary = brief?.geopolitical_summary ?? report.spillover_interpretation
  const debateSummary = brief?.debate_summary ?? finalCall
  const hasReportedAnalystRuns = Boolean(brief?.analyst_runs?.length)
  const analystRuns = brief?.analyst_runs ?? []
  const analystRunCards = buildAnalystRunCards(analystRuns, bundle)
  const generationMode = brief?.generation_mode ?? brief?.provenance?.generation_mode ?? brief?.provenance?.mode ?? null
  const provenanceDetails = buildProvenanceDetails(brief?.provenance ?? null, analystRunCards, brief != null, generationMode)
  const fallbackNotes = buildFallbackNotes({
    hasBrief: brief != null,
    hasMacroSummary: Boolean(brief?.macro_summary),
    hasGeopoliticalSummary: Boolean(brief?.geopolitical_summary),
    hasDebateSummary: Boolean(brief?.debate_summary),
    hasAnalystRuns: hasReportedAnalystRuns,
    evidenceFallback: !(brief?.evidence_cards?.length),
    countryAnalystFallback: !(brief?.country_analysts?.length),
  })

  const macroSummaryBlock: FinalCallSummaryBlock = {
    title: 'Macro report',
    body: macroSummary,
    sourceLabel: brief?.macro_summary ? 'final_call_brief.macro_summary' : 'Fallback: house_report.summary',
    isFallback: !brief?.macro_summary,
  }
  const geopoliticalSummaryBlock: FinalCallSummaryBlock = {
    title: 'Geopolitical issues',
    body: geopoliticalSummary,
    sourceLabel: brief?.geopolitical_summary
      ? 'final_call_brief.geopolitical_summary'
      : 'Fallback: house_report.spillover_interpretation',
    isFallback: !brief?.geopolitical_summary,
  }
  const debateSummaryBlock: FinalCallSummaryBlock = {
    title: 'Debate-generated synthesis',
    body: debateSummary,
    sourceLabel: brief?.debate_summary ? 'final_call_brief.debate_summary' : 'Fallback: legacy final_call',
    isFallback: !brief?.debate_summary,
  }

  return {
    finalCall,
    macroSummary: macroSummaryBlock,
    geopoliticalSummary: geopoliticalSummaryBlock,
    debateSummary: debateSummaryBlock,
    generationMode: generationMode ?? provenanceDetails.generationMode.raw,
    summaryBlocks: {
      macro: macroSummaryBlock,
      geopolitical: geopoliticalSummaryBlock,
      debate: debateSummaryBlock,
    },
    usImplication: brief?.us_implication ?? `미국 시사점: ${report.us_view}`,
    krImplication: brief?.kr_implication ?? `한국 시사점: ${report.kr_view}`,
    topRisks: brief?.top_risks?.length ? brief.top_risks : report.dissent.slice(0, 5),
    evidenceCards: brief?.evidence_cards?.length
      ? brief.evidence_cards.slice(0, 5)
      : refs.map((ref) => evidenceToCard(evidenceById.get(ref))).filter((item): item is LinkedEvidenceCard => item != null),
    countryAnalysts: brief?.country_analysts?.length
      ? brief.country_analysts
      : buildCountryAnalysts(bundle?.country_briefs ?? [], evidenceById),
    analystRuns: analystRunCards,
    analystRunCards,
    rawAnalystRuns: analystRuns,
    provenance: provenanceDetails,
    provenanceDetails,
    rawProvenance: brief?.provenance ?? null,
    fallbackEvidenceRefs: refs,
    fallbackNotes,
  }
}

export function buildCountryAnalysts(
  countryBriefs: NonNullable<ArtifactsBundle['country_briefs']>,
  evidenceById: Map<string, Evidence>,
): CountryAnalystBrief[] {
  const byCountry = new Map(countryBriefs.map((brief) => [brief.country_code, brief]))
  return ['us', 'kr', 'eu', 'jp', 'cn'].flatMap((code) => {
    const brief = byCountry.get(code)
    const mandatory = code === 'us' || code === 'kr'
    if (!brief && !mandatory) return []
    const evidenceCards = (brief?.evidence_cards?.length ? brief.evidence_cards : (brief?.evidence_refs ?? []).map((ref) => evidenceToCard(evidenceById.get(ref))).filter((item): item is LinkedEvidenceCard => item != null)).slice(0, 3)
    const degraded = Boolean(brief?.degraded) || (mandatory && evidenceCards.length === 0)
    return [{
      country_code: code,
      country_name: brief?.country_name ?? COUNTRY_NAMES[code] ?? code.toUpperCase(),
      analyst_label: `${brief?.country_name ?? COUNTRY_NAMES[code] ?? code.toUpperCase()} analyst`,
      visibility: brief?.visibility ?? (mandatory || evidenceCards.length ? 'visible' : 'hidden'),
      degraded,
      degraded_reason: brief?.degraded_reason ?? (degraded ? 'missing_country_relevant_news' : null),
      summary: brief?.summary ?? 'Country analyst remains visible, but linked country news evidence is degraded.',
      evidence_refs: brief?.evidence_refs ?? [],
      evidence_cards: evidenceCards,
    }]
  })
}

function buildAnalystRunCards(
  reportedRuns: FinalCallAnalystRun[],
  bundle: ArtifactsBundle | null,
): FinalCallAnalystRunViewModel[] {
  if (reportedRuns.length > 0) {
    return reportedRuns.map((run, index) => normalizeReportedRun(run, index))
  }

  return (bundle?.debate_trace.messages ?? []).map((message, index) => ({
    id: message.id ?? `debate-trace-${index}`,
    role: formatRoleLabel(message.role ?? 'unknown'),
    phase: formatPhaseLabel(message.phase ?? 'unknown'),
    status: 'trace-only',
    mode: modeMeta(null),
    provider: 'not reported',
    model: 'not reported',
    summary: message.text,
    evidenceRefs: message.evidence_refs,
    messageIds: [message.id ?? `debate-trace-${index}`],
    sourceIds: [],
  }))
}

function normalizeReportedRun(run: FinalCallAnalystRun, index: number): FinalCallAnalystRunViewModel {
  const role = run.role ?? run.analyst_id ?? run.label ?? 'analyst_run'
  const phase = run.phase ?? 'final_call'
  const summary = run.summary ?? run.thesis ?? 'Summary not reported by final_call_brief.analyst_runs.'
  const evidenceRefs = run.evidence_refs ?? run.evidence_ids ?? []
  const messageIds = uniq([
    ...(run.message_id ? [run.message_id] : []),
    ...(run.message_ids ?? []),
  ])
  return {
    id: run.id ?? run.analyst_id ?? messageIds[0] ?? `${role}-${phase}-${index}`,
    role: run.label ?? formatRoleLabel(role),
    phase: formatPhaseLabel(phase),
    status: run.status ?? 'reported',
    mode: modeMeta(run.mode ?? run.status ?? null),
    provider: run.provider ?? 'not reported',
    model: run.model ?? 'not reported',
    summary,
    evidenceRefs,
    messageIds,
    sourceIds: run.source_ids ?? [],
  }
}

function buildProvenanceDetails(
  provenance: FinalCallBriefProvenance | null,
  analystRuns: FinalCallAnalystRunViewModel[],
  hasBackendBrief: boolean,
  explicitGenerationMode: string | null,
): FinalCallProvenanceViewModel {
  const runModes = analystRuns.map((run) => run.mode.raw).filter((value): value is string => value != null)
  const inferredMode = explicitGenerationMode ?? provenance?.generation_mode ?? provenance?.mode ?? inferGenerationMode(runModes, hasBackendBrief)
  const sourceIds = uniq([
    ...(provenance?.source_ids ?? []),
    ...(provenance?.source_claim_ids ?? []),
    ...(provenance?.source_report_ids ?? []),
    ...(provenance?.source_evidence_ids ?? []),
    ...(provenance?.source_message_ids ?? []),
    ...(provenance?.source_consequence_ids ?? []),
    ...(provenance?.evidence_ids ?? []),
  ])
  const generatedByStage = [
    ...entriesFromMap(provenance?.generated_by_stage),
    ...(provenance?.source ? [{ stage: 'Source', value: provenance.source }] : []),
  ]
  const providerByStage = [
    ...entriesFromMap(provenance?.provider_by_stage),
    ...entriesFromMap(provenance?.llm_provider_by_stage),
    ...entriesFromMap(provenance?.providers),
  ]
  const modelByStage = [
    ...entriesFromMap(provenance?.model_by_stage),
    ...entriesFromMap(provenance?.llm_model_by_stage),
    ...entriesFromMap(provenance?.models),
    ...(provenance?.model ? [{ stage: 'Model', value: provenance.model }] : []),
  ]

  return {
    generationMode: modeMeta(inferredMode),
    generatedByStage,
    providerByStage,
    modelByStage,
    sourceIds,
    degradedStages: uniq([...(provenance?.degraded_stages ?? []), ...(provenance?.llm_degraded_stages ?? [])]),
    degradedReason: provenance?.degraded_reason ?? null,
    note: provenance
      ? 'Backend-provided final_call_brief.provenance'
      : 'No provenance object reported; showing legacy/debate trace fallback metadata only.',
  }
}

function inferGenerationMode(runModes: string[], hasBackendBrief: boolean): string | null {
  if (runModes.some((mode) => /degrad|fallback/i.test(mode))) return 'degraded'
  if (runModes.some((mode) => /deterministic|rules?|trace-only/i.test(mode))) return 'deterministic'
  if (runModes.some((mode) => /llm|ai|model/i.test(mode))) return 'llm'
  return hasBackendBrief ? 'not_reported' : 'legacy_fallback'
}

function entriesFromMap(map: Record<string, string | null> | string | null | undefined): FinalCallStageEntry[] {
  if (!map || typeof map === 'string') return []
  return Object.entries(map)
    .filter((entry): entry is [string, string] => typeof entry[1] === 'string' && entry[1].length > 0)
    .map(([stage, value]) => ({ stage: formatStageKey(stage), value }))
}

function modeMeta(mode: string | null): FinalCallModeMeta {
  if (!mode) {
    return {
      raw: null,
      label: 'Mode not reported',
      tone: 'unknown',
      description: 'Backend did not report whether this stage used an LLM, deterministic rules, or fallback logic.',
    }
  }
  const normalized = mode.toLowerCase()
  if (/degrad|fallback|legacy/.test(normalized)) {
    return {
      raw: mode,
      label: `${mode} · degraded/fallback`,
      tone: 'degraded',
      description: 'Partial or fallback generation is reported; do not treat this as a complete AI analyst run.',
    }
  }
  if (/deterministic|rules?|trace-only|not_reported/.test(normalized)) {
    return {
      raw: mode,
      label: `${mode} · no AI run implied`,
      tone: 'deterministic',
      description: 'This is labeled as deterministic or not fully reported, so the UI does not imply an AI call ran.',
    }
  }
  if (/llm|ai|model/.test(normalized)) {
    return {
      raw: mode,
      label: `${mode} · model generated`,
      tone: 'ai',
      description: 'Backend reports model-backed generation for this stage.',
    }
  }
  return {
    raw: mode,
    label: mode,
    tone: 'unknown',
    description: 'Generation mode is custom or unrecognized; inspect provider/model provenance before assuming AI usage.',
  }
}

function buildFallbackNotes(flags: {
  hasBrief: boolean
  hasMacroSummary: boolean
  hasGeopoliticalSummary: boolean
  hasDebateSummary: boolean
  hasAnalystRuns: boolean
  evidenceFallback: boolean
  countryAnalystFallback: boolean
}): string[] {
  const notes: string[] = []
  if (!flags.hasBrief) {
    notes.push('final_call_brief is missing; the panel is using legacy house_report fields and debate_trace fallback metadata.')
  }
  if (!flags.hasMacroSummary) notes.push('macro_summary missing; showing house_report.summary.')
  if (!flags.hasGeopoliticalSummary) notes.push('geopolitical_summary missing; showing spillover_interpretation.')
  if (!flags.hasDebateSummary) notes.push('debate_summary missing; showing legacy final_call text.')
  if (!flags.hasAnalystRuns) notes.push('analyst_runs missing; showing debate_trace turns when available.')
  if (flags.evidenceFallback) notes.push('evidence_cards missing; rebuilt cards from evidence_refs.')
  if (flags.countryAnalystFallback) notes.push('country_analysts missing; rebuilt country analyst cards from country_briefs/evidence.')
  return notes
}

function evidenceToCard(item: Evidence | undefined): LinkedEvidenceCard | null {
  if (!item) return null
  return {
    evidence_id: item.evidence_id,
    title: item.title,
    provider: item.provider,
    source_family: item.source_family,
    observed_at: item.observed_at,
    published_at: item.published_at,
    country_scope: item.country_scope,
    country_name: COUNTRY_NAMES[item.country_scope] ?? item.country_scope.toUpperCase(),
    url: item.source_url,
    freshness: freshnessLabel(item.observed_at),
    summary: item.summary,
  }
}

function formatStageKey(stage: string): string {
  return stage
    .split(/[_:.-]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

function uniq(values: string[]): string[] {
  return Array.from(new Set(values.filter((value) => value.length > 0)))
}

function freshnessLabel(observedAt: string): string {
  const hours = (Date.now() - new Date(observedAt).getTime()) / 3600000
  if (!Number.isFinite(hours)) return 'unknown'
  if (hours < 24) return 'fresh'
  if (hours < 72) return 'recent'
  return 'stale'
}
