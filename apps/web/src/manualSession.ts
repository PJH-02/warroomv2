import { WarRoomApiError } from './api/client.js'

export function describeManualSessionError(error: unknown, sessionId: string | null = null): string {
  const troubleshooting = [
    'If you are using Docker, rebuild and restart the container so the running image matches the current code.',
    'Then reload the page and try Start manual session again.',
  ].join(' ')

  if (error instanceof WarRoomApiError) {
    const apiError = error
    const parts = [apiError.message]
    if (apiError.detail?.error_code) {
      parts.push(`code: ${apiError.detail.error_code}`)
    }
    const resolvedSessionId = apiError.detail?.session_id ?? sessionId
    if (resolvedSessionId) {
      parts.push(`session: ${resolvedSessionId}`)
    }
    const guidance = classifyApiErrorGuidance(apiError)
    return `${parts.join(' · ')}. ${guidance} ${troubleshooting}`.trim()
  }

  const message = error instanceof Error ? error.message : String(error)
  const parts = [message]
  if (sessionId) {
    parts.push(`session: ${sessionId}`)
  }
  return `${parts.join(' · ')}. ${troubleshooting}`
}

function classifyApiErrorGuidance(error: WarRoomApiError): string {
  const message = error.message.toLowerCase()

  if (message.includes('authentication failed') || message.includes('http 401')) {
    return 'Check that your LLM API key is valid and has no inline comment or trailing text in the shell or .env file.'
  }

  if (message.includes('api_key') || message.includes('required for debate_mode=llm')) {
    return 'Set WARROOM_LLM_API_KEY, ZAI_API_KEY, or NVDA_LLM_API_KEY before running live + llm mode.'
  }

  if (message.includes('timed out') || message.includes('timeout')) {
    return 'The LLM provider timed out. Retry once; if it persists, verify provider health and network reachability.'
  }

  return ''
}
