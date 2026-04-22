import assert from 'node:assert/strict'
import test from 'node:test'

import { WarRoomApiError } from '../.tmp/web-tests/api/client.js'
import { describeManualSessionError } from '../.tmp/web-tests/manualSession.js'

test('describeManualSessionError includes backend detail, session id, and docker guidance', () => {
  const error = new WarRoomApiError(
    500,
    {
      error_code: 'session_run_failed',
      message: 'Artifact store write failed',
      session_id: 'session-123',
      retryable: false,
    },
    'fallback message',
  )

  const message = describeManualSessionError(error)

  assert.match(message, /Artifact store write failed/)
  assert.match(message, /code: session_run_failed/)
  assert.match(message, /session: session-123/)
  assert.match(message, /Docker, rebuild and restart the container/i)
})

test('describeManualSessionError falls back to provided session id for generic errors', () => {
  const message = describeManualSessionError(new Error('Request failed'), 'session-xyz')

  assert.match(message, /Request failed/)
  assert.match(message, /session: session-xyz/)
})


test('describeManualSessionError adds auth guidance for malformed or commented key issues', () => {
  const error = new WarRoomApiError(
    401,
    {
      error_code: 'session_run_failed',
      message: 'LLM request failed with HTTP 401: {"error":{"message":"Authentication Failed"}}',
      session_id: 'session-auth',
      retryable: false,
    },
    'fallback message',
  )

  const message = describeManualSessionError(error)

  assert.match(message, /inline comment|trailing text/i)
  assert.match(message, /session: session-auth/)
})

test('describeManualSessionError adds timeout guidance for provider timeouts', () => {
  const error = new WarRoomApiError(
    500,
    {
      error_code: 'session_run_failed',
      message: 'LLM request failed: The read operation timed out',
      session_id: 'session-timeout',
      retryable: true,
    },
    'fallback message',
  )

  const message = describeManualSessionError(error)

  assert.match(message, /provider timed out/i)
  assert.match(message, /session: session-timeout/)
})

test('describeManualSessionError adds missing-key guidance for llm prepare failures', () => {
  const error = new WarRoomApiError(
    400,
    {
      error_code: 'session_prepare_failed',
      message: 'WARROOM_LLM_API_KEY, ZAI_API_KEY, or NVDA_LLM_API_KEY is required for debate_mode=llm',
      session_id: 'session-key',
      retryable: false,
    },
    'fallback message',
  )

  const message = describeManualSessionError(error)

  assert.match(message, /Set WARROOM_LLM_API_KEY, ZAI_API_KEY, or NVDA_LLM_API_KEY/i)
  assert.match(message, /session: session-key/)
})
