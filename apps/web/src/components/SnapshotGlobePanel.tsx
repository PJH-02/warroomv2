import { useState } from 'react'
import type { SnapshotRelationship } from '../contracts'

type SnapshotGlobePanelProps = {
  relationships: SnapshotRelationship[]
}

/** Country positions for the globe projection (Mercator-style). */
const COUNTRY_POSITIONS: Record<string, { x: number; y: number; label: string }> = {
  us: { x: 22, y: 42, label: 'US' },
  kr: { x: 78, y: 42, label: 'KR' },
  eu: { x: 45, y: 32, label: 'EU' },
  jp: { x: 84, y: 38, label: 'JP' },
  cn: { x: 72, y: 40, label: 'CN' },
}

export default function SnapshotGlobePanel({ relationships }: SnapshotGlobePanelProps) {
  const [hoveredRelationship, setHoveredRelationship] = useState<string | null>(null)

  // Collect all unique country codes that appear in relationships
  const involvedCountries = new Set<string>()
  for (const rel of relationships) {
    for (const c of rel.countries) {
      if (c in COUNTRY_POSITIONS) involvedCountries.add(c)
    }
  }

  // Always show all 5 countries even without relationships
  const allCountries = Object.keys(COUNTRY_POSITIONS)

  return (
    <section className="panel globe-panel" aria-labelledby="snapshot-globe-title">
      <div className="panel-heading">
        <p className="eyebrow">Global macro relationships</p>
        <h2 id="snapshot-globe-title">Country relationship globe</h2>
      </div>
      <div className="globe-stage">
        <svg className="globe-arcs" viewBox="0 0 100 100" preserveAspectRatio="none">
          {relationships.map((rel) => {
            const [left, right] = rel.countries
            const source = COUNTRY_POSITIONS[left]
            const target = COUNTRY_POSITIONS[right]
            if (!source || !target) return null
            const highlighted = hoveredRelationship === rel.relationship_id
            return (
              <path
                key={rel.relationship_id}
                d={buildArcPath(source.x, source.y, target.x, target.y)}
                className={highlighted ? 'arc-line arc-highlighted' : 'arc-line'}
                style={{ opacity: highlighted ? 0.95 : 0.4 }}
                onMouseEnter={() => setHoveredRelationship(rel.relationship_id)}
                onMouseLeave={() => setHoveredRelationship(null)}
              />
            )
          })}
        </svg>
        <div className="globe-sphere" aria-hidden="true">
          <div className="globe-sphere-core" />
          <div className="globe-sphere-ring globe-sphere-ring-a" />
          <div className="globe-sphere-ring globe-sphere-ring-b" />
        </div>
        {allCountries.map((code) => {
          const pos = COUNTRY_POSITIONS[code]
          const isInvolved = involvedCountries.has(code)
          return (
            <button
              key={code}
              type="button"
              className={`geo-node${isInvolved ? ' selected' : ''}`}
              style={{
                left: `${pos.x}%`,
                top: `${pos.y}%`,
                width: isInvolved ? '36px' : '28px',
                height: isInvolved ? '36px' : '28px',
                opacity: isInvolved ? 1 : 0.55,
              }}
              tabIndex={-1}
            >
              <span>{pos.label}</span>
            </button>
          )
        })}
      </div>
    </section>
  )
}

function buildArcPath(startX: number, startY: number, endX: number, endY: number) {
  const dx = endX - startX
  const dy = endY - startY
  const controlX = startX + dx * 0.5 - dy * 0.25
  const controlY = startY + dy * 0.5 + dx * 0.15
  return `M ${startX} ${startY} Q ${controlX} ${controlY} ${endX} ${endY}`
}
