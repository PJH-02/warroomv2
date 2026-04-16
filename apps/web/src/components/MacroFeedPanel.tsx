import { useMemo, useState } from 'react'
import type { SnapshotCountrySection, SnapshotHeadline } from '../contracts'

type MacroFeedPanelProps = {
  countries: SnapshotCountrySection[]
  headlines: SnapshotHeadline[]
}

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
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))}m ago`
  if (hours < 24) return `${Math.round(hours)}h ago`
  return `${Math.round(hours / 24)}d ago`
}

export function MacroFeedPanel({ countries, headlines }: MacroFeedPanelProps) {
  const [expandedCountry, setExpandedCountry] = useState<string | null>(null)

  const populatedCountries = useMemo(
    () => countries.filter((country) => country.items.length > 0 || country.headline_count > 0),
    [countries],
  )

  return (
    <div className="macro-feed-panel panel" id="macro-feed-panel">
      <h2 className="panel-title">📊 Latest Snapshot Feed</h2>
      <p className="panel-subtitle">
        {populatedCountries.length} regions · {headlines.length} headlines
      </p>

      <div className="country-cards">
        {populatedCountries.map((country) => (
          <div
            key={country.country_scope}
            className={`country-card ${expandedCountry === country.country_scope ? 'expanded' : ''}`}
            onClick={() =>
              setExpandedCountry(
                expandedCountry === country.country_scope ? null : country.country_scope,
              )
            }
          >
            <div className="country-card-header">
              <span className="country-name">{country.country_name}</span>
              <span className="country-count">
                {country.macro_item_count} indicators · {country.coverage_label}
              </span>
            </div>
            {expandedCountry === country.country_scope ? (
              <div className="country-card-body">
                {country.coverage_notes.length > 0 ? (
                  <p className="mode-note">Coverage notes: {country.coverage_notes.join(' · ')}</p>
                ) : null}
                {country.items.map((item) => (
                  <div key={item.evidence_id} className="macro-item">
                    <div className="macro-item-header">
                      <span className="macro-item-title">{item.title}</span>
                      <span className={`freshness-badge ${freshnessClass(item.observed_at)}`}>
                        {freshnessLabel(item.observed_at)}
                      </span>
                    </div>
                    <div className="macro-item-value">{item.value}</div>
                    <a
                      href={item.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="macro-item-source"
                      onClick={(event) => event.stopPropagation()}
                    >
                      {item.source} ↗
                    </a>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        ))}
      </div>

      {headlines.length > 0 ? (
        <div className="headlines-section">
          <h3 className="headlines-title">📰 Latest Headlines</h3>
          {headlines.map((headline, index) => (
            <div key={headline.evidence_id || index} className="headline-item">
              <span className={`freshness-dot ${freshnessClass(headline.observed_at)}`} />
              <a
                href={headline.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="headline-link"
              >
                {headline.title}
              </a>
              <span className="headline-meta">
                {headline.source} · {headline.country_name} · {headline.age}
              </span>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}
