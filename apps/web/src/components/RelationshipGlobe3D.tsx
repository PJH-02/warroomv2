import { useEffect, useMemo, useRef, useState } from 'react'
import * as d3 from 'd3'

import type {
  GlobeCountryContext,
  GlobeRelationshipArc,
  RelationshipPair,
} from '../viewModels/relationshipViewModel'
import {
  buildGlobeContextCountries,
  buildGlobeRelationshipArcs,
  relationshipCategoryLabel,
} from '../viewModels/relationshipViewModel'

type RelationshipGlobe3DProps = {
  pairs: RelationshipPair[]
  selectedPairId: string | null
  onSelectPair: (id: string) => void
}

type WorldGeoJson = GeoJSON.FeatureCollection<GeoJSON.Geometry, GeoJSON.GeoJsonProperties>
type GlobeViewState = { lambda: number; phi: number }
type Projection = d3.GeoProjection

const INITIAL_ROTATION: GlobeViewState = { lambda: -84, phi: -20 }

const COUNTRY_LAYER_COLORS: Record<string, string> = {
  geopolitics: '#ff7043',
  resources: '#43e897',
  industry: '#e8e8e8',
  risk: '#ff4b6e',
}

const RELATION_STYLES: Record<string, { color: string; dash?: string; width: number }> = {
  alliance_cooperation: { color: 'rgba(56,190,255,0.62)', width: 1.8 },
  hostility_war: { color: 'rgba(255,60,80,0.76)', dash: '4,3', width: 2.2 },
  tension_conflict: { color: 'rgba(255,160,40,0.68)', dash: '7,4', width: 1.7 },
  economy_trade: { color: 'rgba(67,232,151,0.54)', width: 1.5 },
  competition: { color: 'rgba(192,132,252,0.58)', dash: '3,3', width: 1.3 },
}

const LEGEND_ROWS: Array<{ key: string; label: string }> = [
  { key: 'alliance_cooperation', label: '동맹·협력' },
  { key: 'hostility_war', label: '적대·전쟁' },
  { key: 'tension_conflict', label: '긴장·갈등' },
  { key: 'economy_trade', label: '경제·무역' },
  { key: 'competition', label: '경쟁' },
]

export function RelationshipGlobe3D({ pairs, selectedPairId, onSelectPair }: RelationshipGlobe3DProps) {
  const wrapRef = useRef<HTMLDivElement | null>(null)
  const svgRef = useRef<SVGSVGElement | null>(null)
  const animationRef = useRef<number | null>(null)
  const pauseUntilRef = useRef(0)
  const lastFrameRef = useRef<number | null>(null)
  const [world, setWorld] = useState<WorldGeoJson | null>(null)
  const [rotation, setRotation] = useState<GlobeViewState>(INITIAL_ROTATION)
  const [size, setSize] = useState({ width: 900, height: 620 })
  const [hoveredArc, setHoveredArc] = useState<GlobeRelationshipArc | null>(null)
  const contextCountries = useMemo(() => buildGlobeContextCountries(pairs), [pairs])
  const arcs = useMemo(() => buildGlobeRelationshipArcs(pairs), [pairs])

  useEffect(() => {
    let cancelled = false
    fetch('/world-countries.geojson')
      .then((response) => response.json())
      .then((payload: WorldGeoJson) => { if (!cancelled) setWorld(payload) })
      .catch(() => { if (!cancelled) setWorld(null) })
    return () => { cancelled = true }
  }, [])

  useEffect(() => {
    const element = wrapRef.current
    if (!element) return undefined
    const observer = new ResizeObserver(([entry]) => {
      const rect = entry.contentRect
      setSize({ width: Math.max(520, rect.width), height: Math.max(520, rect.height) })
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    const tick = (timestamp: number) => {
      const previous = lastFrameRef.current ?? timestamp
      const delta = Math.min(64, timestamp - previous)
      lastFrameRef.current = timestamp
      if (timestamp > pauseUntilRef.current) {
        setRotation((current) => ({ ...current, lambda: current.lambda - delta * 0.009 }))
      }
      animationRef.current = requestAnimationFrame(tick)
    }
    animationRef.current = requestAnimationFrame(tick)
    return () => {
      if (animationRef.current != null) cancelAnimationFrame(animationRef.current)
    }
  }, [])

  const projection = useMemo(() => {
    const scale = Math.min(size.width, size.height) * 0.455
    return d3.geoOrthographic().scale(scale).translate([size.width / 2, size.height / 2]).rotate([rotation.lambda, rotation.phi, 0]).clipAngle(90)
  }, [rotation.lambda, rotation.phi, size.height, size.width])

  const path = useMemo(() => d3.geoPath(projection), [projection])
  const graticule = useMemo(() => d3.geoGraticule10(), [])

  useEffect(() => {
    if (!svgRef.current) return undefined
    const svg = d3.select(svgRef.current)
    const drag = d3.drag<SVGSVGElement, unknown>()
      .on('start', () => { pauseUntilRef.current = performance.now() + 6000 })
      .on('drag', (event) => {
        pauseUntilRef.current = performance.now() + 6000
        setRotation((current) => ({
          lambda: current.lambda + event.dx * 0.36,
          phi: Math.max(-65, Math.min(65, current.phi - event.dy * 0.28)),
        }))
      })
    svg.call(drag)
    return () => { svg.on('.drag', null) }
  }, [])

  const activeTooltip = hoveredArc ?? arcs.find((arc) => arc.id === selectedPairId) ?? null

  return (
    <section className="panel globe-panel relationship-globe-3d reference-style-globe" aria-labelledby="relationship-globe-3d-title">
      <div className="reference-map-header">
        <div>
          <p className="eyebrow">Global relationship intelligence</p>
          <h2 id="relationship-globe-3d-title">3D 지정학 관계 지도</h2>
        </div>
        <div className="reference-map-stats">
          <span>{contextCountries.length} countries</span>
          <span>{arcs.length} active links</span>
        </div>
      </div>
      <div ref={wrapRef} className="reference-globe-wrap d3-reference-globe-wrap" data-testid="relationship-globe-3d" data-country-count={contextCountries.length}>
        <svg ref={svgRef} className="reference-globe-svg" width={size.width} height={size.height}>
          <defs>
            <radialGradient id="warroom-gGrad" cx="62%" cy="34%" r="72%">
              <stop offset="0%" stopColor="#1e2d50" />
              <stop offset="38%" stopColor="#111827" />
              <stop offset="75%" stopColor="#080d16" />
              <stop offset="100%" stopColor="#020408" />
            </radialGradient>
            <radialGradient id="warroom-specGrad" cx="68%" cy="30%" r="35%">
              <stop offset="0%" stopColor="rgba(180,200,255,0.16)" />
              <stop offset="50%" stopColor="rgba(140,170,240,0.05)" />
              <stop offset="100%" stopColor="transparent" />
            </radialGradient>
            <radialGradient id="warroom-rimDark" cx="50%" cy="50%" r="50%">
              <stop offset="58%" stopColor="transparent" />
              <stop offset="85%" stopColor="rgba(0,0,0,0.28)" />
              <stop offset="100%" stopColor="rgba(0,0,0,0.68)" />
            </radialGradient>
          </defs>
          <circle cx={size.width / 2} cy={size.height / 2} r={projection.scale()} fill="url(#warroom-gGrad)" />
          <path className="reference-graticule" d={path(graticule) ?? undefined} />
          {world?.features.map((feature, index) => <path key={index} className="reference-land" d={path(feature) ?? undefined} />)}
          {arcs.map((arc) => <RelationshipArcPath key={arc.id} arc={arc} projection={projection} selected={arc.id === selectedPairId} onSelect={onSelectPair} onHover={setHoveredArc} />)}
          {contextCountries.map((country) => <CountryMarker key={country.code} country={country} projection={projection} />)}
          <circle cx={size.width / 2} cy={size.height / 2} r={projection.scale()} fill="url(#warroom-specGrad)" pointerEvents="none" />
          <circle cx={size.width / 2} cy={size.height / 2} r={projection.scale()} fill="url(#warroom-rimDark)" pointerEvents="none" />
        </svg>
        <div className="reference-reference-legend" aria-label="relationship legend">
          <div className="leg-title">RELATION TYPES</div>
          {LEGEND_ROWS.map((row) => <div key={row.key} className="leg-row"><div className={`leg-line rel-line-${row.key}`} /><span>{row.label}</span></div>)}
        </div>
        <div className="reference-globe-controls" aria-label="globe controls">
          <button type="button" className="globe-btn" onClick={() => { pauseUntilRef.current = performance.now() + 4500; setRotation((current) => ({ ...current, lambda: current.lambda + 18 })) }}>◀</button>
          <button type="button" className="globe-btn" onClick={() => setRotation(INITIAL_ROTATION)}>⟳</button>
          <button type="button" className="globe-btn" onClick={() => { pauseUntilRef.current = performance.now() + 4500; setRotation((current) => ({ ...current, lambda: current.lambda - 18 })) }}>▶</button>
        </div>
        {activeTooltip ? (
          <aside className="globe-hover-card conn-popup-card">
            <div className="cp-header-lite"><span className={`cp-type ${activeTooltip.category}`}>{relationshipCategoryLabel(activeTooltip.category)}</span><strong>{activeTooltip.sourceName} ↔ {activeTooltip.targetName}</strong></div>
            <p>{activeTooltip.summary}</p>
            {activeTooltip.referenceOnly ? <p className="mode-note">참고 HTML 관계입니다. WarRoom 증거 카드가 연결된 활성 관계는 더 밝게 표시됩니다.</p> : null}
            <div className="cp-key-items">{activeTooltip.channels.slice(0, 5).map((channel) => <span key={channel} className="metric-pill subdued-pill">{channel}</span>)}</div>
            {activeTooltip.sourceUrls.length > 0 ? <p className="mode-note">Source: {activeTooltip.sourceUrls[0]}</p> : null}
          </aside>
        ) : null}
      </div>
      <p className="mode-note">회색 국가는 지리적 맥락이며, 밝은 국가명과 컬러 연결선만 WarRoom 증거에 연결된 활성 관계입니다.</p>
    </section>
  )
}

function CountryMarker({ country, projection }: { country: GlobeCountryContext; projection: Projection }) {
  if (!isVisible(country.coordinates, projection)) return null
  const point = projection(country.coordinates)
  if (!point) return null
  const color = COUNTRY_LAYER_COLORS[country.layer]
  const radius = country.active ? 5.2 : 3.8
  return (
    <g transform={`translate(${point[0]},${point[1]})`} className="reference-country-marker">
      <circle r={radius + 4} fill={color} opacity={country.active ? 0.12 : 0.06} />
      <circle r={radius} fill={color} stroke="rgba(255,255,255,0.72)" strokeWidth={country.active ? 1.5 : 0.8} />
      <text className={country.active ? 'reference-country-label active' : 'reference-country-label'} y={radius + 15} textAnchor="middle">{country.label}</text>
    </g>
  )
}

function RelationshipArcPath({ arc, projection, selected, onSelect, onHover }: { arc: GlobeRelationshipArc; projection: Projection; selected: boolean; onSelect: (id: string) => void; onHover: (arc: GlobeRelationshipArc | null) => void }) {
  if (!isVisible(arc.sourcePosition, projection) && !isVisible(arc.targetPosition, projection)) return null
  const source = projection(arc.sourcePosition)
  const target = projection(arc.targetPosition)
  if (!source || !target) return null
  const dx = target[0] - source[0]
  const dy = target[1] - source[1]
  const controlX = source[0] + dx * 0.5 - dy * 0.24
  const controlY = source[1] + dy * 0.5 + dx * 0.24
  const style = RELATION_STYLES[arc.category] ?? RELATION_STYLES.tension_conflict
  const d = `M ${source[0]} ${source[1]} Q ${controlX} ${controlY} ${target[0]} ${target[1]}`
  return (
    <g>
      <path className="reference-conn-line" d={d} fill="none" stroke={style.color} strokeWidth={(selected ? style.width + 1.8 : style.width) * (arc.referenceOnly ? 0.7 : 1.25)} strokeDasharray={style.dash} opacity={arc.referenceOnly ? 0.38 : selected ? 0.96 : 0.78} />
      <path className="reference-conn-hit" d={d} fill="none" stroke="transparent" strokeWidth={18} onMouseEnter={() => onHover(arc)} onMouseLeave={() => onHover(null)} onClick={() => onSelect(arc.id)} />
    </g>
  )
}

function isVisible(coordinates: [number, number], projection: Projection): boolean {
  const rotate = projection.rotate()
  const distance = d3.geoDistance(coordinates, [-rotate[0], -rotate[1]])
  return distance <= Math.PI / 2
}
