import { useCallback, useState } from 'react'

type ExportPanelProps = {
  exportText: string
}

export function ExportPanel({ exportText }: ExportPanelProps) {
  const [copied, setCopied] = useState(false)

  const handleCopy = useCallback(async () => {
    if (!navigator?.clipboard || !exportText) {
      return
    }
    await navigator.clipboard.writeText(exportText)
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1500)
  }, [exportText])

  return (
    <section className="panel export-panel" aria-labelledby="export-panel-title">
      <div className="panel-heading">
        <p className="eyebrow">Backend-owned export</p>
        <h2 id="export-panel-title">Copy-ready briefing chunk</h2>
      </div>
      <p className="panel-subtitle">
        This text is shaped by the backend snapshot contract so the frontend does not rebuild it.
      </p>
      <div className="mode-row">
        <button type="button" className="primary-action" disabled={!exportText} onClick={() => void handleCopy()}>
          {copied ? 'Copied' : 'Copy export text'}
        </button>
      </div>
      <pre className="export-text-block">{exportText || 'No export text available yet.'}</pre>
    </section>
  )
}
