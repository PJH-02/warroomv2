import type { LinkedEvidenceCard } from '../contracts'

export function EvidenceCardList({ cards, fallbackRefs = [] }: { cards: LinkedEvidenceCard[]; fallbackRefs?: string[] }) {
  if (cards.length === 0) {
    return fallbackRefs.length ? (
      <div className="evidence-card-grid">
        {fallbackRefs.slice(0, 5).map((ref) => <span key={ref} className="metric-pill subdued-pill">{ref}</span>)}
      </div>
    ) : <p className="empty-state">연결된 증거 카드가 아직 없습니다.</p>
  }
  return (
    <div className="evidence-card-grid">
      {cards.slice(0, 5).map((card) => (
        <a key={card.evidence_id} className="evidence-card" href={card.url} target="_blank" rel="noopener noreferrer">
          <span className="evidence-card-meta">{card.provider} · {card.country_name} · {card.freshness}</span>
          <strong>{card.title}</strong>
          <span>{card.summary}</span>
        </a>
      ))}
    </div>
  )
}
