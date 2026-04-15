import { useEffect, useMemo, useState } from 'react'

import type { ArtifactBundle } from '../viewModels/sessionViewModel'
import { formatPhaseLabel, formatRoleLabel } from '../viewModels/sessionViewModel'
import { buildGlobeViewModel, type GlobeArc, type GlobeNode } from '../viewModels/globeViewModel'

type GlobePanelProps = {
  bundle: ArtifactBundle | null
  selectedMessageId: string | null
  onSelectMessage: (messageId: string) => void
}

type ProjectedPoint = {
  x: number
  y: number
  visible: boolean
}

const GLOBE_RADIUS = 130
const GLOBE_CENTER = { x: 170, y: 170 }
const DEFAULT_SELECTION = 'us'

export function GlobePanel({ bundle, selectedMessageId, onSelectMessage }: GlobePanelProps) {
  const globe = useMemo(() => buildGlobeViewModel(bundle), [bundle])
  const [rotation, setRotation] = useState(8)
  const [selectedId, setSelectedId] = useState<string>(DEFAULT_SELECTION)

  useEffect(() => {
    if (globe.nodes.some((node) => node.id === selectedId) || globe.arcs.some((arc) => arc.id === selectedId)) {
      return
    }
    setSelectedId(globe.nodes[0]?.id ?? DEFAULT_SELECTION)
  }, [globe, selectedId])

  const selectedNode = globe.nodes.find((node) => node.id === selectedId) ?? null
  const selectedArc = globe.arcs.find((arc) => arc.id === selectedId) ?? null
  const projection = useMemo(() => buildProjection(rotation), [rotation])

  return (
    <section className="panel globe-panel" aria-labelledby="globe-title">
      <div className="panel-heading">
        <p className="eyebrow">Thin trusted globe</p>
        <h2 id="globe-title">Geographic consequence map</h2>
      </div>
      <div className="globe-layout">
        <div className="globe-stage">
          <div className="globe-toolbar" aria-label="Globe controls">
            <button type="button" className="ghost-action" onClick={() => setRotation((value) => value - 28)}>
              Rotate left
            </button>
            <button type="button" className="ghost-action" onClick={() => setRotation(8)}>
              Reset
            </button>
            <button type="button" className="ghost-action" onClick={() => setRotation((value) => value + 28)}>
              Rotate right
            </button>
          </div>
          <svg className="globe-canvas" viewBox="0 0 340 340" role="img" aria-label="Interactive macro consequence globe">
            <defs>
              <radialGradient id="globe-fill" cx="32%" cy="28%">
                <stop offset="0%" stopColor="rgba(125, 211, 252, 0.72)" />
                <stop offset="48%" stopColor="rgba(37, 99, 235, 0.34)" />
                <stop offset="100%" stopColor="rgba(8, 17, 31, 0.95)" />
              </radialGradient>
            </defs>
            <circle
              cx={GLOBE_CENTER.x}
              cy={GLOBE_CENTER.y}
              r={GLOBE_RADIUS}
              fill="url(#globe-fill)"
              stroke="rgba(148, 163, 184, 0.28)"
              strokeWidth="1.4"
            />
            {renderGlobeGrid(projection)}
            {globe.arcs.map((arc) => renderArc(arc, globe.nodes, projection, selectedId, setSelectedId))}
            {globe.nodes.map((node) => renderNode(node, projection, selectedId, setSelectedId))}
          </svg>
          <div className="globe-chip-row" role="list" aria-label="Globe entities">
            {globe.nodes.map((node) => (
              <button
                key={node.id}
                type="button"
                className={selectedId === node.id ? 'entity-chip selected' : 'entity-chip'}
                onClick={() => setSelectedId(node.id)}
              >
                {node.label}
              </button>
            ))}
            {globe.arcs.map((arc) => (
              <button
                key={arc.id}
                type="button"
                className={selectedId === arc.id ? 'entity-chip selected' : 'entity-chip'}
                onClick={() => setSelectedId(arc.id)}
              >
                {arc.label}
              </button>
            ))}
          </div>
        </div>
        <aside className="globe-detail" aria-live="polite">
          {selectedNode ? (
            <NodeDetail
              node={selectedNode}
              selectedMessageId={selectedMessageId}
              onSelectMessage={onSelectMessage}
            />
          ) : selectedArc ? (
            <ArcDetail
              arc={selectedArc}
              nodes={globe.nodes}
              selectedMessageId={selectedMessageId}
              onSelectMessage={onSelectMessage}
            />
          ) : (
            <p className="empty-state">Select a country or relationship to inspect the supporting evidence.</p>
          )}
        </aside>
      </div>
    </section>
  )
}

function NodeDetail({
  node,
  selectedMessageId,
  onSelectMessage,
}: {
  node: GlobeNode
  selectedMessageId: string | null
  onSelectMessage: (messageId: string) => void
}) {
  return (
    <div className="detail-stack">
      <div>
        <p className="eyebrow">Country focus</p>
        <h3>{node.label}</h3>
      </div>
      <p>{node.summary}</p>
      <dl className="detail-metrics">
        <div>
          <dt>Frozen refs</dt>
          <dd>{node.evidenceCount}</dd>
        </div>
        <div>
          <dt>Avg importance</dt>
          <dd>{Math.round(node.averageImportance * 100)}%</dd>
        </div>
      </dl>
      <div>
        <h4>Top evidence</h4>
        <p>{node.topEvidenceTitle}</p>
      </div>
      <div>
        <h4>Active channels</h4>
        <p className="tag-row">{node.channels.length > 0 ? node.channels.join(' · ') : 'No spillover tags yet'}</p>
      </div>
      <LinkedTurns
        messages={node.linkedMessages}
        selectedMessageId={selectedMessageId}
        onSelectMessage={onSelectMessage}
      />
    </div>
  )
}

function ArcDetail({
  arc,
  nodes,
  selectedMessageId,
  onSelectMessage,
}: {
  arc: GlobeArc
  nodes: GlobeNode[]
  selectedMessageId: string | null
  onSelectMessage: (messageId: string) => void
}) {
  const source = nodes.find((node) => node.id === arc.sourceId)
  const target = nodes.find((node) => node.id === arc.targetId)

  return (
    <div className="detail-stack">
      <div>
        <p className="eyebrow">Relationship arc</p>
        <h3>{arc.label}</h3>
      </div>
      <p>{arc.summary}</p>
      <dl className="detail-metrics">
        <div>
          <dt>Intensity</dt>
          <dd>{Math.round(arc.intensity * 100)}%</dd>
        </div>
        <div>
          <dt>Evidence refs</dt>
          <dd>{arc.evidenceIds.length}</dd>
        </div>
      </dl>
      <div>
        <h4>Path</h4>
        <p>
          {source?.label ?? arc.sourceId} ↔ {target?.label ?? arc.targetId}
        </p>
      </div>
      <div>
        <h4>Spillover channels</h4>
        <p className="tag-row">{arc.channels.length > 0 ? arc.channels.join(' · ') : 'No tagged channels yet'}</p>
      </div>
      <LinkedTurns
        messages={arc.linkedMessages}
        selectedMessageId={selectedMessageId}
        onSelectMessage={onSelectMessage}
      />
    </div>
  )
}

function LinkedTurns({
  messages,
  selectedMessageId,
  onSelectMessage,
}: {
  messages: GlobeNode['linkedMessages']
  selectedMessageId: string | null
  onSelectMessage: (messageId: string) => void
}) {
  return (
    <div>
      <h4>Linked debate turns</h4>
      {messages.length > 0 ? (
        <ol className="linked-turns">
          {messages.slice(0, 4).map((message) => (
            <li key={message.id}>
              <button
                type="button"
                className={selectedMessageId === message.id ? 'linked-turn selected' : 'linked-turn'}
                onClick={() => onSelectMessage(message.id)}
              >
                <strong>
                  Turn {message.turn_index} · {formatRoleLabel(message.role)}
                </strong>
                <span>{formatPhaseLabel(message.phase)}</span>
                <span>{message.text}</span>
              </button>
            </li>
          ))}
        </ol>
      ) : (
        <p className="empty-state">Debate links appear when evidence refs are attached to the frozen snapshot.</p>
      )}
    </div>
  )
}

function renderNode(
  node: GlobeNode,
  project: (latitude: number, longitude: number) => ProjectedPoint,
  selectedId: string,
  onSelect: (id: string) => void,
) {
  const point = project(node.latitude, node.longitude)
  if (!point.visible) {
    return null
  }

  const radius = 7 + node.evidenceCount * 2 + node.averageImportance * 8
  const isSelected = selectedId === node.id

  return (
    <g key={node.id} className="globe-node" onClick={() => onSelect(node.id)}>
      <circle
        cx={point.x}
        cy={point.y}
        r={radius}
        fill={nodeFill(node.id)}
        stroke={isSelected ? '#f8fafc' : 'rgba(8, 17, 31, 0.88)'}
        strokeWidth={isSelected ? 3 : 1.6}
      />
      <text x={point.x} y={point.y - radius - 8} textAnchor="middle" className="globe-label">
        {node.label}
      </text>
    </g>
  )
}

function renderArc(
  arc: GlobeArc,
  nodes: GlobeNode[],
  project: (latitude: number, longitude: number) => ProjectedPoint,
  selectedId: string,
  onSelect: (id: string) => void,
) {
  const source = nodes.find((node) => node.id === arc.sourceId)
  const target = nodes.find((node) => node.id === arc.targetId)
  if (!source || !target) {
    return null
  }

  const sourcePoint = project(source.latitude, source.longitude)
  const targetPoint = project(target.latitude, target.longitude)
  if (!sourcePoint.visible && !targetPoint.visible) {
    return null
  }

  const controlX = (sourcePoint.x + targetPoint.x) / 2
  const controlY = Math.min(sourcePoint.y, targetPoint.y) - 45 - arc.intensity * 36
  const isSelected = selectedId === arc.id

  return (
    <path
      key={arc.id}
      d={`M ${sourcePoint.x} ${sourcePoint.y} Q ${controlX} ${controlY} ${targetPoint.x} ${targetPoint.y}`}
      fill="none"
      stroke={arcStroke(arc)}
      strokeOpacity={isSelected ? 0.98 : 0.7}
      strokeWidth={isSelected ? 4 : 2 + arc.intensity * 3}
      strokeDasharray={isSelected ? '0' : '7 6'}
      onClick={() => onSelect(arc.id)}
    />
  )
}

function renderGlobeGrid(project: (latitude: number, longitude: number) => ProjectedPoint) {
  const latitudeLines = [-45, -10, 20, 50]
  const longitudeLines = [-120, -60, 0, 60, 120]

  return (
    <g aria-hidden="true">
      {latitudeLines.map((latitude) => (
        <path
          key={`lat-${latitude}`}
          d={samplePath(project, latitude, 'latitude')}
          className="globe-grid-line"
        />
      ))}
      {longitudeLines.map((longitude) => (
        <path
          key={`lon-${longitude}`}
          d={samplePath(project, longitude, 'longitude')}
          className="globe-grid-line"
        />
      ))}
    </g>
  )
}

function samplePath(
  project: (latitude: number, longitude: number) => ProjectedPoint,
  fixedValue: number,
  axis: 'latitude' | 'longitude',
): string {
  const segments: string[] = []
  let drawing = false

  for (let step = -180; step <= 180; step += 8) {
    const point =
      axis === 'latitude' ? project(fixedValue, step) : project(step / 2, fixedValue)
    if (!point.visible) {
      drawing = false
      continue
    }
    segments.push(`${drawing ? 'L' : 'M'} ${point.x} ${point.y}`)
    drawing = true
  }

  return segments.join(' ')
}

function buildProjection(rotation: number) {
  const rotationRadians = degToRad(rotation)
  const centerLatitude = degToRad(18)

  return (latitude: number, longitude: number): ProjectedPoint => {
    const lat = degToRad(latitude)
    const lon = degToRad(longitude) - rotationRadians

    const cosLat = Math.cos(lat)
    const x = GLOBE_RADIUS * cosLat * Math.sin(lon)
    const y =
      -GLOBE_RADIUS *
      (Math.cos(centerLatitude) * Math.sin(lat) -
        Math.sin(centerLatitude) * cosLat * Math.cos(lon))
    const visible =
      Math.sin(centerLatitude) * Math.sin(lat) +
        Math.cos(centerLatitude) * cosLat * Math.cos(lon) >
      0

    return {
      x: GLOBE_CENTER.x + x,
      y: GLOBE_CENTER.y + y,
      visible,
    }
  }
}

function degToRad(value: number): number {
  return (value * Math.PI) / 180
}

function nodeFill(id: GlobeNode['id']): string {
  if (id === 'kr') {
    return '#f472b6'
  }
  if (id === 'global') {
    return '#a78bfa'
  }
  return '#38bdf8'
}

function arcStroke(arc: GlobeArc): string {
  const firstChannel = arc.channels[0]
  if (firstChannel === 'usd') {
    return '#f59e0b'
  }
  if (firstChannel === 'exports') {
    return '#34d399'
  }
  if (firstChannel === 'risk_sentiment') {
    return '#f472b6'
  }
  return '#7dd3fc'
}
