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
