import { useMemo, useState } from 'react'
import type { Evidence, CountryScope } from '../contracts'

type CountrySection = {
  scope: CountryScope
  name: string
  items: Evidence[]
  headlines: Evidence[]
}

const COUNTRY_NAMES: Record<string, string> = {
  us: '🇺🇸 United States',
  kr: '🇰🇷 South Korea',
  eu: '🇪🇺 Eurozone',
  jp: '🇯🇵 Japan',
  cn: '🇨🇳 China',
  global: '🌍 Global',
}

const COUNTRY_ORDER: CountryScope[] = ['us', 'kr', 'eu', 'jp', 'cn', 'global']

function freshnessClass(observedAt: string | null): string {
  if (!observedAt) return 'freshness-unknown'
  const hours = (Date.now() - new Date(observedAt).getTime()) / 3600000
  if (hours < 12) return 'freshness-fresh'
  if (hours < 48) return 'freshness-recent'
  return 'freshness-stale'
}

function freshnessLabel(observedAt: string | null): string {
  if (!observedAt) return '—'
  const hours = (Date.now() - new Date(observedAt).getTime()) / 3600000
  if (hours < 1) return `${Math.round(hours * 60)}m ago`
  if (hours < 24) return `${Math.round(hours)}h ago`
  return `${Math.round(hours / 24)}d ago`
}

export function MacroFeedPanel({ evidence }: { evidence: Evidence[] }) {
  const [expandedCountry, setExpandedCountry] = useState<string | null>(null)

  const sections = useMemo<CountrySection[]>(() => {
    return COUNTRY_ORDER
      .map((scope) => {
        const scopeItems = evidence.filter((e) => e.country_scope === scope)
        return {
          scope,
          name: COUNTRY_NAMES[scope] ?? scope,
          items: scopeItems.filter(
            (e) => e.category === 'macro_series' || e.category === 'market_proxy' || e.category === 'official_release',
          ),
          headlines: scopeItems.filter((e) => e.category === 'news'),
        }
      })
      .filter((s) => s.items.length > 0 || s.headlines.length > 0)
  }, [evidence])

  const allHeadlines = useMemo(() => {
    return evidence
      .filter((e) => e.category === 'news')
      .sort((a, b) => new Date(b.observed_at).getTime() - new Date(a.observed_at).getTime())
      .slice(0, 15)
  }, [evidence])

  return (
    <div className="macro-feed-panel" id="macro-feed-panel">
      <h2 className="panel-title">📊 Macro Intelligence Feed</h2>
      <p className="panel-subtitle">
        {evidence.length} evidence items across {sections.length} regions
      </p>

      {/* Country Cards */}
      <div className="country-cards">
        {sections.map((section) => (
          <div
            key={section.scope}
            className={`country-card ${expandedCountry === section.scope ? 'expanded' : ''}`}
            onClick={() =>
              setExpandedCountry(expandedCountry === section.scope ? null : section.scope)
            }
          >
            <div className="country-card-header">
              <span className="country-name">{section.name}</span>
              <span className="country-count">{section.items.length} indicators</span>
            </div>
            {expandedCountry === section.scope && (
              <div className="country-card-body">
                {section.items.map((item) => (
                  <div key={item.evidence_id} className="macro-item">
                    <div className="macro-item-header">
                      <span className="macro-item-title">{item.title}</span>
                      <span className={`freshness-badge ${freshnessClass(item.observed_at)}`}>
                        {freshnessLabel(item.observed_at)}
                      </span>
                    </div>
                    <div className="macro-item-value">
                      {(item.metadata as Record<string, unknown>)?.observed_value as string ??
                        item.summary}
                    </div>
                    <a
                      href={item.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="macro-item-source"
                      onClick={(e) => e.stopPropagation()}
                    >
                      {item.provider} ↗
                    </a>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Headlines */}
      {allHeadlines.length > 0 && (
        <div className="headlines-section">
          <h3 className="headlines-title">📰 Latest Headlines</h3>
          {allHeadlines.map((item, idx) => (
            <div key={item.evidence_id || idx} className="headline-item">
              <span className={`freshness-dot ${freshnessClass(item.observed_at)}`} />
              <a
                href={item.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="headline-link"
              >
                {item.title}
              </a>
              <span className="headline-meta">
                {item.provider} · {freshnessLabel(item.observed_at)}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
