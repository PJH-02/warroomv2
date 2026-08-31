import assert from "node:assert/strict"
import test from "node:test"

import { getPrimaryAnalystRunConfigIssue, resolveDataMode, resolveDebateMode, resolveLlmRolloutStage } from '../.tmp/web-tests/runMode.js'

test('run mode helpers resolve defaults and supported analyst-run config', () => {
  assert.equal(resolveDataMode('live'), 'live')
  assert.equal(resolveDataMode(undefined), 'demo')
  assert.equal(resolveDebateMode('llm'), 'llm')
  assert.equal(resolveDebateMode(undefined), 'deterministic')
  assert.equal(resolveLlmRolloutStage(undefined), 'full')
  assert.equal(getPrimaryAnalystRunConfigIssue('live', 'llm'), null)
})

test('run mode helper explains unsupported primary analyst-run combinations', () => {
  assert.match(getPrimaryAnalystRunConfigIssue('demo', 'llm') ?? '', /requires VITE_WARROOM_DATA_MODE=live/)
  assert.match(getPrimaryAnalystRunConfigIssue('live', 'deterministic') ?? '', /requires VITE_WARROOM_DEBATE_MODE=llm/)
  assert.match(getPrimaryAnalystRunConfigIssue('demo', 'deterministic') ?? '', /requires live data and llm debate mode/)
})
