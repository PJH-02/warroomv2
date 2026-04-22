import type { CountryAnalystBrief } from '../contracts'
import { EvidenceCardList } from './EvidenceCardList'

export function CountryAnalystCard({ analyst }: { analyst: CountryAnalystBrief }) {
  return (
    <article className={analyst.degraded ? 'country-analyst-card degraded' : 'country-analyst-card'}>
      <div className="relationship-chip-header">
        <strong>{analyst.country_name}</strong>
        <span className={analyst.degraded ? 'metric-pill coverage-missing' : 'metric-pill coverage-ok'}>
          {analyst.degraded ? 'Degraded' : 'Linked'}
        </span>
      </div>
      <p>{analyst.summary}</p>
      {analyst.degraded_reason ? <p className="mode-note">근거 상태: {analyst.degraded_reason}</p> : null}
      <EvidenceCardList cards={analyst.evidence_cards ?? []} fallbackRefs={analyst.evidence_refs} />
    </article>
  )
}
