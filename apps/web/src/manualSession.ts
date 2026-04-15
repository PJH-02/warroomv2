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
    return `${parts.join(' · ')}. ${troubleshooting}`
  }

  const message = error instanceof Error ? error.message : String(error)
  const parts = [message]
  if (sessionId) {
    parts.push(`session: ${sessionId}`)
  }
  return `${parts.join(' · ')}. ${troubleshooting}`
}
