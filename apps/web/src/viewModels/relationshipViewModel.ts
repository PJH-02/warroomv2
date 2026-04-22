import type { GeoArc, GeoNode, SnapshotRelationship, SnapshotRelationshipCategory } from '../contracts/index.js'

export type RelationshipStyleKey = SnapshotRelationshipCategory | 'economy_trade' | 'competition' | 'tension_conflict' | 'alliance_cooperation' | 'hostility_war'

export type RelationshipPair = {
  id: string
  countries: string[]
  countryNames: string[]
  categories: RelationshipStyleKey[]
  channels: string[]
  summaries: string[]
  evidenceRefs: string[]
  sourceUrls: string[]
  intensity: number
  referenceOnly?: boolean
}

const RELATIONSHIP_LABELS: Record<string, string> = {
  alliance_cooperation: '동맹/협력',
  hostility_war: '충돌/전쟁',
  tension_conflict: '긴장',
  economy_trade: '무역/경제',
  competition: '경쟁',
}

export const RELATIONSHIP_TAXONOMY: Record<string, { label: string; className: string }> = Object.fromEntries(
  Object.entries(RELATIONSHIP_LABELS).map(([key, label]) => [key, { label, className: `relationship-${key}` }]),
)

export function buildSnapshotRelationshipPairs(relationships: SnapshotRelationship[]): RelationshipPair[] {
  const pairs = new Map<string, RelationshipPair>()
  for (const relationship of relationships) {
    const countries = relationship.countries.slice(0, 2)
    if (countries.length < 2) continue
    const key = countries.slice().sort().join('-')
    const current = pairs.get(key) ?? {
      id: key,
      countries,
      countryNames: relationship.country_names,
      categories: [],
      channels: [],
      summaries: [],
      evidenceRefs: [],
      sourceUrls: [],
      intensity: 0,
    }
    current.categories = unique([...current.categories, relationship.category])
    current.channels = unique([...current.channels, ...relationship.channels])
    current.summaries = unique([...current.summaries, relationship.summary])
    current.evidenceRefs = unique([...current.evidenceRefs, ...relationship.evidence_refs])
    current.sourceUrls = unique([...current.sourceUrls, ...relationship.source_urls])
    current.intensity = Math.min(1, current.intensity + 0.25)
    pairs.set(key, current)
  }
  return [...pairs.values()]
}

export function buildGeoRelationshipPairs(nodes: GeoNode[], arcs: GeoArc[]): RelationshipPair[] {
  const names = new Map(nodes.map((node) => [node.country_code, node.country_name]))
  const pairs = new Map<string, RelationshipPair>()
  for (const arc of arcs) {
    const countries = [arc.source_country_code, arc.target_country_code]
    const key = countries.slice().sort().join('-')
    const current = pairs.get(key) ?? {
      id: key,
      countries,
      countryNames: countries.map((code) => names.get(code) ?? code.toUpperCase()),
      categories: [],
      channels: [],
      summaries: [],
      evidenceRefs: [],
      sourceUrls: [],
      intensity: 0,
    }
    current.categories = unique([...current.categories, (arc.relationship_category ?? 'tension_conflict') as RelationshipStyleKey])
    current.channels = unique([...current.channels, ...(arc.channels ?? [arc.relation_type])])
    current.summaries = unique([...current.summaries, arc.summary])
    current.evidenceRefs = unique([...current.evidenceRefs, ...arc.evidence_refs])
    current.sourceUrls = unique([...current.sourceUrls, ...(arc.source_urls ?? [])])
    current.intensity = Math.max(current.intensity, arc.intensity)
    pairs.set(key, current)
  }
  return [...pairs.values()]
}

export function relationshipCategoryLabel(category: string): string {
  return RELATIONSHIP_TAXONOMY[category]?.label ?? category
}

function unique<T>(items: T[]): T[] {
  return [...new Set(items.filter(Boolean))]
}

export type GlobeCountryContext = {
  code: string
  name: string
  flag: string
  label: string
  layer: CountryLayer
  coordinates: [number, number]
  active: boolean
}

export type GlobeRelationshipArc = {
  id: string
  sourceCode: string
  targetCode: string
  sourceName: string
  targetName: string
  sourcePosition: [number, number]
  targetPosition: [number, number]
  category: RelationshipStyleKey
  channels: string[]
  summary: string
  evidenceRefs: string[]
  sourceUrls: string[]
  color: [number, number, number, number]
  intensity: number
  referenceOnly?: boolean
}

export const RELATIONSHIP_COLORS: Record<string, [number, number, number, number]> = {
  alliance_cooperation: [56, 190, 255, 210],
  hostility_war: [255, 60, 80, 230],
  tension_conflict: [255, 160, 40, 220],
  economy_trade: [67, 232, 151, 205],
  competition: [192, 132, 252, 215],
}

export type CountryLayer = 'geopolitics' | 'resources' | 'industry' | 'risk'

type CountrySeed = {
  code: string
  name: string
  flag: string
  layer: CountryLayer
  coordinates: [number, number]
}

const COUNTRY_CONTEXT: CountrySeed[] = [
  { code: 'us', name: '미국', flag: '🇺🇸', layer: 'geopolitics', coordinates: [-98, 39] },
  { code: 'cn', name: '중국', flag: '🇨🇳', layer: 'geopolitics', coordinates: [105, 35] },
  { code: 'jp', name: '일본', flag: '🇯🇵', layer: 'industry', coordinates: [138, 36] },
  { code: 'kr', name: '한국', flag: '🇰🇷', layer: 'industry', coordinates: [127, 37] },
  { code: 'de', name: '독일', flag: '🇩🇪', layer: 'industry', coordinates: [10, 51] },
  { code: 'ru', name: '러시아', flag: '🇷🇺', layer: 'resources', coordinates: [90, 60] },
  { code: 'in', name: '인도', flag: '🇮🇳', layer: 'geopolitics', coordinates: [78, 21] },
  { code: 'sa', name: '사우디아라비아', flag: '🇸🇦', layer: 'resources', coordinates: [45, 24] },
  { code: 'tw', name: '대만', flag: '🇹🇼', layer: 'geopolitics', coordinates: [121, 23.5] },
  { code: 'ir', name: '이란', flag: '🇮🇷', layer: 'risk', coordinates: [53, 32] },
  { code: 'au', name: '호주', flag: '🇦🇺', layer: 'resources', coordinates: [133, -25] },
  { code: 'br', name: '브라질', flag: '🇧🇷', layer: 'resources', coordinates: [-51, -14] },
  { code: 'cl', name: '칠레', flag: '🇨🇱', layer: 'resources', coordinates: [-71, -30] },
  { code: 'ua', name: '우크라이나', flag: '🇺🇦', layer: 'risk', coordinates: [32, 49] },
  { code: 'ng', name: '나이지리아', flag: '🇳🇬', layer: 'resources', coordinates: [8, 9] },
  { code: 'cd', name: '콩고민주공화국', flag: '🇨🇩', layer: 'resources', coordinates: [25, -4] },
  { code: 'kp', name: '북한', flag: '🇰🇵', layer: 'risk', coordinates: [127.5, 40] },
  { code: 'gb', name: '영국', flag: '🇬🇧', layer: 'industry', coordinates: [-1, 52] },
  { code: 'fr', name: '프랑스', flag: '🇫🇷', layer: 'geopolitics', coordinates: [2, 46] },
  { code: 'tr', name: '튀르키예', flag: '🇹🇷', layer: 'geopolitics', coordinates: [35, 39] },
  { code: 'il', name: '이스라엘', flag: '🇮🇱', layer: 'risk', coordinates: [35, 31.5] },
  { code: 'pk', name: '파키스탄', flag: '🇵🇰', layer: 'risk', coordinates: [70, 30] },
  { code: 'vn', name: '베트남', flag: '🇻🇳', layer: 'industry', coordinates: [107, 16] },
  { code: 'id', name: '인도네시아', flag: '🇮🇩', layer: 'resources', coordinates: [117, -5] },
  { code: 'mx', name: '멕시코', flag: '🇲🇽', layer: 'industry', coordinates: [-102, 24] },
  { code: 'pl', name: '폴란드', flag: '🇵🇱', layer: 'geopolitics', coordinates: [20, 52] },
  { code: 'za', name: '남아프리카공화국', flag: '🇿🇦', layer: 'resources', coordinates: [25, -29] },
  { code: 'eg', name: '이집트', flag: '🇪🇬', layer: 'geopolitics', coordinates: [30, 26] },
  { code: 'ar', name: '아르헨티나', flag: '🇦🇷', layer: 'resources', coordinates: [-64, -34] },
  { code: 'ca', name: '캐나다', flag: '🇨🇦', layer: 'resources', coordinates: [-106, 56] },
  { code: 'my', name: '말레이시아', flag: '🇲🇾', layer: 'industry', coordinates: [109, 4] },
  { code: 'sg', name: '싱가포르', flag: '🇸🇬', layer: 'industry', coordinates: [103.8, 1.3] },
  { code: 'ae', name: 'UAE', flag: '🇦🇪', layer: 'industry', coordinates: [54, 24] },
  { code: 'th', name: '태국', flag: '🇹🇭', layer: 'industry', coordinates: [101, 15] }
]


const REFERENCE_RELATIONSHIPS: Array<{ from: string; to: string; type: string; label: string }> = [
  { from: 'us', to: 'cn', type: 'rival', label: '패권 경쟁' },
  { from: 'us', to: 'ru', type: 'rival', label: '신냉전 대립' },
  { from: 'us', to: 'ir', type: 'rival', label: '군사 충돌' },
  { from: 'us', to: 'gb', type: 'ally', label: 'AUKUS·Five Eyes' },
  { from: 'us', to: 'de', type: 'tension', label: 'NATO 내 갈등' },
  { from: 'us', to: 'jp', type: 'ally', label: 'QUAD·칩4' },
  { from: 'us', to: 'kr', type: 'ally', label: '한미동맹·칩4' },
  { from: 'us', to: 'tw', type: 'ally', label: '반도체 동맹' },
  { from: 'us', to: 'au', type: 'ally', label: 'AUKUS·QUAD' },
  { from: 'us', to: 'ua', type: 'ally', label: '군사 지원' },
  { from: 'us', to: 'in', type: 'ally', label: 'QUAD 파트너' },
  { from: 'us', to: 'sa', type: 'ally', label: '페트로달러·안보' },
  { from: 'us', to: 'br', type: 'tension', label: '관세·탈달러 갈등' },
  { from: 'us', to: 'cl', type: 'ally', label: '광물 파트너십' },
  { from: 'us', to: 'ng', type: 'trade', label: '에너지 대안 협력' },
  { from: 'us', to: 'cd', type: 'compete', label: '광물 주도권 경쟁' },
  { from: 'cn', to: 'ru', type: 'ally', label: '전략적 동반자' },
  { from: 'cn', to: 'ir', type: 'ally', label: '反미 협력축' },
  { from: 'cn', to: 'kp', type: 'ally', label: 'CRINK 협력' },
  { from: 'cn', to: 'tw', type: 'rival', label: '통일 압박·분쟁' },
  { from: 'cn', to: 'jp', type: 'tension', label: '역사·영토 갈등' },
  { from: 'cn', to: 'kr', type: 'tension', label: '사드·무역 보복' },
  { from: 'cn', to: 'in', type: 'tension', label: '국경 분쟁·경쟁' },
  { from: 'cn', to: 'sa', type: 'trade', label: '원유 최대 교역' },
  { from: 'cn', to: 'br', type: 'trade', label: 'BRICS 자원 교역' },
  { from: 'cn', to: 'ng', type: 'trade', label: 'BRI 인프라 투자' },
  { from: 'cn', to: 'cd', type: 'ally', label: '코발트 독점' },
  { from: 'ru', to: 'ua', type: 'rival', label: '전쟁 — 3년 차' },
  { from: 'ru', to: 'kp', type: 'ally', label: '군수 동맹' },
  { from: 'ru', to: 'de', type: 'rival', label: '에너지 단절' },
  { from: 'ru', to: 'ir', type: 'ally', label: 'CRINK 군사 협력' },
  { from: 'sa', to: 'ir', type: 'rival', label: '수니-시아 패권 전쟁' },
  { from: 'kp', to: 'kr', type: 'rival', label: '분단 적대 관계' },
  { from: 'jp', to: 'kr', type: 'tension', label: '역사·독도 갈등' },
  { from: 'in', to: 'ru', type: 'trade', label: '원유 거래·전략 자율' },
  { from: 'de', to: 'ru', type: 'rival', label: '에너지 전쟁 (위 러-독 참조)' },
  { from: 'au', to: 'cn', type: 'tension', label: '보복 관세·탈중국' },
  { from: 'br', to: 'in', type: 'trade', label: 'BRICS 협력' },
  { from: 'cl', to: 'cn', type: 'trade', label: '구리·리튬 교역' },
  { from: 'us', to: 'fr', type: 'ally', label: 'NATO·유럽 동맹' },
  { from: 'fr', to: 'de', type: 'ally', label: '프랑코-독일 EU 엔진' },
  { from: 'fr', to: 'ru', type: 'rival', label: '우크라이나 갈등' },
  { from: 'fr', to: 'cn', type: 'trade', label: '경제 교류·Airbus' },
  { from: 'fr', to: 'ng', type: 'tension', label: '사헬 철수·아프리카 갈등' },
  { from: 'tr', to: 'us', type: 'tension', label: 'NATO 내 갈등' },
  { from: 'tr', to: 'ru', type: 'trade', label: '에너지·중재 협력' },
  { from: 'tr', to: 'sa', type: 'tension', label: '중동 패권 경쟁' },
  { from: 'tr', to: 'cn', type: 'trade', label: '위구르·무역 딜레마' },
  { from: 'tr', to: 'ir', type: 'tension', label: '시리아 이해충돌' },
  { from: 'il', to: 'us', type: 'ally', label: '최대 동맹·군사 지원' },
  { from: 'il', to: 'sa', type: 'tension', label: '아브라함 협정 vs 가자' },
  { from: 'il', to: 'ir', type: 'rival', label: '존재적 적대관계' },
  { from: 'il', to: 'eg', type: 'ally', label: '평화협정·가자 중재' },
  { from: 'il', to: 'tr', type: 'rival', label: '단교 후 갈등' },
  { from: 'pk', to: 'cn', type: 'ally', label: 'CPEC·철천지 동맹' },
  { from: 'pk', to: 'in', type: 'rival', label: '핵 대치·카슈미르' },
  { from: 'pk', to: 'us', type: 'tension', label: '테러와의 전쟁·갈등' },
  { from: 'vn', to: 'us', type: 'ally', label: '포괄적 전략 파트너십' },
  { from: 'vn', to: 'cn', type: 'tension', label: '남중국해·역사 갈등' },
  { from: 'id', to: 'us', type: 'trade', label: '전략 파트너십·니켈' },
  { from: 'id', to: 'cn', type: 'trade', label: 'BRI 투자·남중국해' },
  { from: 'mx', to: 'us', type: 'tension', label: 'USMCA·이민·관세 갈등' },
  { from: 'mx', to: 'cn', type: 'trade', label: '중국 우회 수출 허브' },
  { from: 'pl', to: 'us', type: 'ally', label: 'NATO 최전선 동맹' },
  { from: 'pl', to: 'ru', type: 'rival', label: '역사적 적대·현재 위협' },
  { from: 'pl', to: 'de', type: 'ally', label: 'EU·경제 협력' },
  { from: 'za', to: 'us', type: 'tension', label: 'ICC 이스라엘 제소 갈등' },
  { from: 'za', to: 'cn', type: 'trade', label: 'BRICS 자원 교역' },
  { from: 'eg', to: 'us', type: 'ally', label: '중동 안정 파트너' },
  { from: 'eg', to: 'sa', type: 'ally', label: '아랍 동맹·재정 지원' },
  { from: 'ar', to: 'us', type: 'ally', label: '밀레이 親美 선회' },
  { from: 'ar', to: 'br', type: 'tension', label: '메르코수르·경쟁' },
  { from: 'ar', to: 'cn', type: 'trade', label: '자원 교역·채무' },
  { from: 'ca', to: 'us', type: 'tension', label: '트럼프 관세·병합 위협' },
  { from: 'ca', to: 'cn', type: 'tension', label: '관계 악화·화웨이' },
  { from: 'my', to: 'us', type: 'trade', label: '반도체 공급망 파트너' },
  { from: 'my', to: 'cn', type: 'trade', label: '최대 무역 파트너' },
  { from: 'sg', to: 'us', type: 'ally', label: '아시아 금융 허브 동맹' },
  { from: 'sg', to: 'cn', type: 'trade', label: '최대 무역·중국 자본 허브' },
  { from: 'ae', to: 'us', type: 'ally', label: '아브라함 협정·안보' },
  { from: 'ae', to: 'cn', type: 'trade', label: '에너지·투자 협력' },
  { from: 'ae', to: 'sa', type: 'ally', label: '걸프 협력회의 동맹' },
  { from: 'ae', to: 'ir', type: 'rival', label: '걸프 긴장·드론 공격' },
  { from: 'th', to: 'us', type: 'ally', label: '동맹조약·군사 협력' },
  { from: 'th', to: 'cn', type: 'trade', label: '최대 교역·EV 투자' },
  { from: 'th', to: 'jp', type: 'trade', label: '일본 자동차·제조 협력' }
]

const REFERENCE_TYPE_TO_CATEGORY: Record<string, RelationshipStyleKey> = {
  ally: 'alliance_cooperation',
  rival: 'hostility_war',
  tension: 'tension_conflict',
  trade: 'economy_trade',
  compete: 'competition',
}

export function buildGlobeContextCountries(pairs: RelationshipPair[]): GlobeCountryContext[] {
  const active = new Set(pairs.flatMap((pair) => pair.countries))
  return COUNTRY_CONTEXT.map((country) => ({
    ...country,
    label: `${country.flag} ${country.name}`,
    active: active.has(country.code),
  }))
}

export function buildGlobeRelationshipArcs(pairs: RelationshipPair[]): GlobeRelationshipArc[] {
  const countryByCode = new Map(COUNTRY_CONTEXT.map((country) => [country.code, country]))
  const pairByKey = new Map(pairs.map((pair) => [relationshipKey(pair.countries[0], pair.countries[1]), pair]))
  const warRoomArcs = pairs.flatMap((pair) => buildArcForPair(pair, countryByCode, true))
  const referenceArcs = REFERENCE_RELATIONSHIPS.flatMap((relationship) => {
    const key = relationshipKey(relationship.from, relationship.to)
    if (pairByKey.has(key)) return []
    const source = countryByCode.get(relationship.from)
    const target = countryByCode.get(relationship.to)
    if (!source || !target) return []
    const category = REFERENCE_TYPE_TO_CATEGORY[relationship.type] ?? 'tension_conflict'
    return [{
      id: `ref:${relationship.from}:${relationship.to}:${relationship.type}`,
      sourceCode: relationship.from,
      targetCode: relationship.to,
      sourceName: source.name,
      targetName: target.name,
      sourcePosition: source.coordinates,
      targetPosition: target.coordinates,
      category,
      channels: [relationship.label],
      summary: `참고 관계: ${source.name} ↔ ${target.name} · ${relationship.label}`,
      evidenceRefs: [],
      sourceUrls: [],
      color: relationshipColor(category, false),
      intensity: 0.18,
      referenceOnly: true,
    }]
  })
  return [...referenceArcs, ...warRoomArcs]
}

function buildArcForPair(
  pair: RelationshipPair,
  countryByCode: Map<string, CountrySeed>,
  active: boolean,
): GlobeRelationshipArc[] {
  const [sourceCode, targetCode] = pair.countries
  const source = countryByCode.get(sourceCode)
  const target = countryByCode.get(targetCode)
  if (!source || !target) return []
  const category = pair.categories[0] ?? 'tension_conflict'
  return [{
    id: pair.id,
    sourceCode,
    targetCode,
    sourceName: source.name,
    targetName: target.name,
    sourcePosition: source.coordinates,
    targetPosition: target.coordinates,
    category,
    channels: pair.channels,
    summary: pair.summaries[0] ?? 'WarRoom evidence-backed relationship.',
    evidenceRefs: pair.evidenceRefs,
    sourceUrls: pair.sourceUrls,
    color: relationshipColor(category, active),
    intensity: Math.max(0.35, pair.intensity),
    referenceOnly: !active,
  }]
}

function relationshipKey(left: string, right: string): string {
  return [left, right].sort().join('-')
}

export function relationshipColor(category: string, active = true): [number, number, number, number] {
  const color = RELATIONSHIP_COLORS[category] ?? RELATIONSHIP_COLORS.tension_conflict
  return active ? color : [color[0], color[1], color[2], 72]
}
