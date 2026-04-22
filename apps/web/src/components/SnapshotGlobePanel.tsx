import type { SnapshotRelationship } from '../contracts'
import { RelationshipGlobe3D } from './RelationshipGlobe3D'
import { buildSnapshotRelationshipPairs } from '../viewModels/relationshipViewModel'

type SnapshotGlobePanelProps = {
  relationships: SnapshotRelationship[]
  selectedPairId?: string | null
  onSelectPair?: (id: string) => void
}

export default function SnapshotGlobePanel({ relationships, selectedPairId = null, onSelectPair = () => undefined }: SnapshotGlobePanelProps) {
  return (
    <RelationshipGlobe3D
      pairs={buildSnapshotRelationshipPairs(relationships)}
      selectedPairId={selectedPairId}
      onSelectPair={onSelectPair}
    />
  )
}
