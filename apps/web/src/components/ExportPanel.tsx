import { useCallback, useState } from 'react'
import type { Evidence } from '../contracts'

const COUNTRY_NAMES: Record<string, string> = {
  us: 'United States',
  kr: 'South Korea',
  eu: 'Eurozone',
  jp: 'Japan',
  cn: 'China',
  global: 'Global',
}

function formatExportText(evidence: Evidence[]): string {
  const now = new Date().toISOString()
  const lines: string[] = []
  lines.push(`=== MACRO INTELLIGENCE BRIEFING (${now}) ===`)
  lines.push(`Total evidence items: ${evidence.length}`)
  lines.push('')

  // Group by country
  const byCountry = new Map<string, Evidence[]>()
  for (const item of evidence) {
    const scope = item.country_scope
    if (!byCountry.has(scope)) byCountry.set(scope, [])
    byCountry.get(scope)!.push(item)
  }

  // Macro data sections
  for (const [scope, items] of byCountry) {
    const macroItems = items.filter(
      (e) => e.category === 'macro_series' || e.category === 'market_proxy' || e.category === 'official_release',
    )
    if (macroItems.length === 0) continue
    lines.push(`## ${COUNTRY_NAMES[scope] ?? scope}`)
    for (const item of macroItems) {
      const value = (item.metadata as Record<string, unknown>)?.observed_value ?? '—'
      lines.push(`  - ${item.title}: ${value}  [${item.provider}]`)
      lines.push(`    Source: ${item.source_url}`)
    }
    lines.push('')
  }

  // Headlines
  const newsItems = evidence
    .filter((e) => e.category === 'news')
    .sort((a, b) => new Date(b.observed_at).getTime() - new Date(a.observed_at).getTime())
    .slice(0, 20)

  if (newsItems.length > 0) {
    lines.push('## Headlines')
    for (const [idx, item] of newsItems.entries()) {
      lines.push(`  ${idx + 1}. "${item.title}"`)
      lines.push(`     [${item.provider}] ${item.source_url}`)
    }
    lines.push('')
  }

  // Relationships
  const channelsByCountry = new Map<string, Set<string>>()
  for (const item of evidence) {
    for (const ch of item.spillover_channels) {
      if (!channelsByCountry.has(item.country_scope))
        channelsByCountry.set(item.country_scope, new Set())
      channelsByCountry.get(item.country_scope)!.add(ch)
    }
  }
  const scopes = [...channelsByCountry.keys()].sort()
  if (scopes.length > 1) {
    lines.push('## Cross-Country Relationships')
    for (let i = 0; i < scopes.length; i++) {
      for (let j = i + 1; j < scopes.length; j++) {
        const shared = [...(channelsByCountry.get(scopes[i]) ?? [])].filter((ch) =>
          channelsByCountry.get(scopes[j])?.has(ch),
        )
        if (shared.length > 0) {
          const from = COUNTRY_NAMES[scopes[i]] ?? scopes[i]
          const to = COUNTRY_NAMES[scopes[j]] ?? scopes[j]
          lines.push(`  - ${from}↔${to}: ${shared.join(', ')}`)
        }
      }
    }
    lines.push('')
  }

  return lines.join('\n')
}

export function ExportPanel({ evidence }: { evidence: Evidence[] }) {
  const [copied, setCopied] = useState(false)
  const [showPreview, setShowPreview] = useState(false)

  const exportText = formatExportText(evidence)

  const handleCopy = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(exportText)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // Fallback
      const textarea = document.createElement('textarea')
      textarea.value = exportText
      document.body.appendChild(textarea)
      textarea.select()
      document.execCommand('copy')
      document.body.removeChild(textarea)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    }
  }, [exportText])

  return (
    <div className="export-panel" id="export-panel">
      <h2 className="panel-title">📋 Export for AI Analysis</h2>
      <p className="panel-subtitle">
        Copy structured data to paste into ChatGPT, Claude, or any LLM
      </p>

      <div className="export-actions">
        <button className={`export-btn ${copied ? 'copied' : ''}`} onClick={handleCopy}>
          {copied ? '✓ Copied!' : '📋 Copy to Clipboard'}
        </button>
        <button
          className="export-btn secondary"
          onClick={() => setShowPreview(!showPreview)}
        >
          {showPreview ? 'Hide Preview' : '👁 Preview'}
        </button>
      </div>

      {showPreview && (
        <pre className="export-preview">{exportText}</pre>
      )}
    </div>
  )
}
