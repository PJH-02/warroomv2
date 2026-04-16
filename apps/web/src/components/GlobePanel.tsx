import type { GeoArc, GeoNode } from '../viewModels/sessionViewModel'

type GlobePanelProps = {
  nodes: GeoNode[]
  arcs: GeoArc[]
  selectedCountryCode: string | null
  selectedConsequenceId: string | null
  onSelectCountry: (countryCode: string) => void
}

export default function GlobePanel({
  nodes,
  arcs,
  selectedCountryCode,
  selectedConsequenceId,
  onSelectCountry,
}: GlobePanelProps) {
  const positions = new Map(nodes.map((node) => [node.country_code, projectNode(node)]))

  return (
    <section className="panel globe-panel" aria-labelledby="globe-title">
      <div className="panel-heading">
        <p className="eyebrow">Thin globe milestone</p>
        <h2 id="globe-title">Country relationship globe</h2>
      </div>
      <div className="globe-stage">
        <svg className="globe-arcs" viewBox="0 0 100 100" preserveAspectRatio="none">
          {arcs.map((arc) => {
            const source = positions.get(arc.source_country_code)
            const target = positions.get(arc.target_country_code)
            if (!source || !target) {
              return null
            }
            const highlighted =
              arc.source_country_code === selectedCountryCode ||
              arc.target_country_code === selectedCountryCode ||
              arc.id === selectedConsequenceId
            return (
              <path
                key={arc.id}
                d={buildArcPath(source.x, source.y, target.x, target.y)}
                className={highlighted ? 'arc-line arc-highlighted' : 'arc-line'}
                style={{ opacity: 0.35 + arc.intensity * 0.65 }}
              />
            )
          })}
        </svg>
        <div className="globe-sphere" aria-hidden="true">
          <div className="globe-sphere-core" />
          <div className="globe-sphere-ring globe-sphere-ring-a" />
          <div className="globe-sphere-ring globe-sphere-ring-b" />
        </div>
        {nodes.map((node) => {
          const point = positions.get(node.country_code)
          const selected = node.country_code === selectedCountryCode
          return (
            <button
              key={node.country_code}
              type="button"
              className={selected ? 'geo-node selected' : 'geo-node'}
              style={{
                left: `${point?.x ?? 50}%`,
                top: `${point?.y ?? 50}%`,
                width: `${22 + node.weight * 22}px`,
                height: `${22 + node.weight * 22}px`,
              }}
              onClick={() => onSelectCountry(node.country_code)}
            >
              <span>{node.country_code.toUpperCase()}</span>
            </button>
          )
        })}
      </div>
      <ul className="geo-legend compact-list">
        {arcs.map((arc) => (
          <li key={arc.id}>
            <strong>
              {arc.source_country_code.toUpperCase()} → {arc.target_country_code.toUpperCase()}
            </strong>{' '}
            · {arc.relation_type} · {arc.summary}
          </li>
        ))}
      </ul>
    </section>
  )
}

function projectNode(node: GeoNode) {
  return {
    x: 50 + (node.longitude / 180) * 34,
    y: 50 - (node.latitude / 90) * 34,
  }
}

function buildArcPath(startX: number, startY: number, endX: number, endY: number) {
  const dx = endX - startX
  const dy = endY - startY
  const controlX = startX + dx * 0.5 - dy * 0.2
  const controlY = startY + dy * 0.5 + dx * 0.2
  return `M ${startX} ${startY} Q ${controlX} ${controlY} ${endX} ${endY}`
}
