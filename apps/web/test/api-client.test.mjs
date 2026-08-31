import assert from 'node:assert/strict'
import test from 'node:test'

import {
  WarRoomApiError,
  createWarRoomApiClient,
  parseSseMessages,
  parseWarRoomEventStream,
} from '../.tmp/web-tests/api/client.js'
import {
  fixtureArtifactsBundle,
  fixtureRunSessionResponse,
  fixtureSession,
  fixtureSnapshot,
  fixtureSnapshotExportText,
  fixtureSnapshotSummary,
} from '../.tmp/web-tests/fixtures/sessionFixtures.js'

function jsonResponse(payload, init = {}) {
  return new Response(JSON.stringify(payload), {
    status: init.status ?? 200,
    headers: { 'content-type': 'application/json', ...(init.headers ?? {}) },
  })
}

test('createWarRoomApiClient encodes manual create, prepare, and run session requests', async () => {
  const calls = []
  const client = createWarRoomApiClient({
    baseUrl: 'http://war-room.local/',
    fetchFn: async (url, init = {}) => {
      calls.push({ url, init })
      if (String(url).endsWith('/api/sessions')) {
        return jsonResponse(fixtureSession, { status: 201 })
      }
      if (String(url).endsWith('/prepare')) {
        return jsonResponse({ session: fixtureSession, snapshot: fixtureSnapshot })
      }
      return jsonResponse(fixtureRunSessionResponse)
    },
  })

  const created = await client.createSession({
    room_id: 'room-a',
    session_id: 'fixture-session',
    data_mode: 'demo',
    debate_mode: 'deterministic',
    metadata: { operator: 'test' },
  })
  const prepared = await client.prepareSession('fixture-session', {
    data_mode: 'demo',
    debate_mode: 'deterministic',
  })
  const run = await client.runSession('fixture-session', { attack_budget: 4 })

  assert.equal(created.session_id, 'fixture-session')
  assert.equal(prepared.snapshot.snapshot_id, 'fixture-session:snapshot')
  assert.equal(run.session.status, 'completed')
  assert.equal(calls[0].url, 'http://war-room.local/api/sessions')
  assert.equal(calls[0].init.method, 'POST')
  assert.equal(JSON.parse(calls[0].init.body).metadata.operator, 'test')
  assert.equal(JSON.parse(calls[0].init.body).data_mode, 'demo')
  assert.equal(JSON.parse(calls[0].init.body).debate_mode, 'deterministic')
  assert.equal(calls[1].url, 'http://war-room.local/api/sessions/fixture-session/prepare')
  assert.equal(JSON.parse(calls[1].init.body).data_mode, 'demo')
  assert.equal(calls[2].url, 'http://war-room.local/api/sessions/fixture-session/run')
  assert.equal(JSON.parse(calls[2].init.body).attack_budget, 4)
})

test('createWarRoomApiClient runs backend-owned analyst debate', async () => {
  const calls = []
  const client = createWarRoomApiClient({
    baseUrl: 'http://war-room.local/',
    fetchFn: async (url, init = {}) => {
      calls.push({ url, init })
      return jsonResponse({
        session: { ...fixtureSession, status: 'completed' },
        artifact_refs: ['fixture-session/final_report.json', 'fixture-session/summary.md'],
        final_report: {
          session_id: 'fixture-session',
          title: 'Macro report',
          executive_summary: 'House view',
          macro_section: 'Macro',
          geopolitical_section: 'Geo',
          critic_section: 'Critic',
          market_implications: ['Risk assets'],
          top_risks: ['Policy surprise'],
          watch_items: ['FOMC'],
          evidence_refs: ['us-rates'],
          generation_mode: 'llm_debate',
          provider: 'fake-provider',
          model: 'fake-model',
        },
        debate_rounds: 2,
        final_round_index: 1,
        stopped_reason: 'critic_clean',
      })
    },
  })

  const result = await client.runAnalystDebate({
    data_mode: 'live',
    debate_mode: 'llm',
    max_rounds: 3,
  })

  assert.equal(calls[0].url, 'http://war-room.local/api/analyst-runs')
  assert.equal(calls[0].init.method, 'POST')
  assert.equal(JSON.parse(calls[0].init.body).data_mode, 'live')
  assert.equal(result.final_report.generation_mode, 'llm_debate')
  assert.equal(result.artifact_refs.includes('fixture-session/summary.md'), true)
})

test('client builds typed query reads and artifact bundle responses', async () => {
  const calls = []
  const client = createWarRoomApiClient({
    fetchFn: async (url) => {
      calls.push(String(url))
      if (String(url).includes('/artifacts')) {
        return jsonResponse(fixtureArtifactsBundle)
      }
      return jsonResponse([fixtureSession])
    },
  })

  const sessions = await client.listSessions({ roomId: 'room-a', status: 'created' })
  const bundle = await client.fetchArtifactsBundle('fixture-session')

  assert.equal(calls[0], '/api/sessions?room_id=room-a&status=created')
  assert.equal(sessions[0].metadata.trigger, 'manual')
  assert.equal(bundle.debate_trace.messages[0].phase, 'macro_pre_read')
  assert.equal(bundle.house_view.session_id, 'fixture-session')
  assert.equal(bundle.house_report.title, 'House View First Report')
  assert.equal(bundle.geo_relationships.nodes[0].country_code, 'us')
  assert.equal(bundle.coverage.packet_status.US_PACKET, true)
  assert.equal(bundle.country_briefs[0].country_code, 'us')
})

test('client preserves final call brief debate and provenance fields', async () => {
  const enrichedBundle = {
    ...fixtureArtifactsBundle,
    house_report: {
      ...fixtureArtifactsBundle.house_report,
      final_call_brief: {
        ...fixtureArtifactsBundle.house_report.final_call_brief,
        macro_summary: 'Macro summary from PM synthesis.',
        geopolitical_summary: 'Geopolitical summary from debate context.',
        debate_summary: 'Debate summary from attacks, rebuttals, and verdicts.',
        analyst_runs: [
          {
            role: 'portfolio_manager',
            phase: 'pm_synthesis',
            mode: 'llm',
            status: 'completed',
            summary: 'PM synthesis reconciles the surviving claims.',
            evidence_refs: ['us-rates', 'kr-fx'],
            message_id: 'turn-7',
            provider: 'primary',
            model: 'glm-4.7-flash',
            degraded_reason: null,
          },
        ],
        provenance: {
          generation_mode: 'llm_debate',
          generated_by_stage: 'pm_synthesis',
          source_message_ids: ['turn-7'],
          source_claim_ids: ['claim-1'],
          llm_active_stages: ['pm_synthesis'],
          llm_degraded_stages: [],
          llm_provider_by_stage: { pm_synthesis: 'primary' },
          llm_model_by_stage: { pm_synthesis: 'glm-4.7-flash' },
        },
      },
    },
  }
  const client = createWarRoomApiClient({
    fetchFn: async () => jsonResponse(enrichedBundle),
  })

  const bundle = await client.fetchArtifactsBundle('fixture-session')
  const brief = bundle.house_report.final_call_brief

  assert.equal(brief.macro_summary, 'Macro summary from PM synthesis.')
  assert.equal(brief.geopolitical_summary, 'Geopolitical summary from debate context.')
  assert.equal(brief.debate_summary, 'Debate summary from attacks, rebuttals, and verdicts.')
  assert.deepEqual(brief.analyst_runs[0].evidence_refs, ['us-rates', 'kr-fx'])
  assert.equal(brief.provenance.generation_mode, 'llm_debate')
  assert.deepEqual(brief.provenance.source_message_ids, ['turn-7'])
})

test('client raises typed API errors from backend envelopes', async () => {
  const client = createWarRoomApiClient({
    fetchFn: async () =>
      jsonResponse(
        {
          detail: {
            error_code: 'session_not_found',
            message: 'Unknown session_id: missing',
            session_id: 'missing',
            retryable: false,
          },
        },
        { status: 404 },
      ),
  })

  await assert.rejects(
    () => client.fetchSession('missing'),
    (error) => {
      assert.equal(error instanceof WarRoomApiError, true)
      assert.equal(error.status, 404)
      assert.equal(error.detail.error_code, 'session_not_found')
      return true
    },
  )
})

test('SSE helpers parse replay streams and ignore keep-alive comments', () => {
  const event = fixtureRunSessionResponse.events[0]
  const stream = [
    `id: ${event.event_id}`,
    `event: ${event.event_type}`,
    `data: ${JSON.stringify(event)}`,
    '',
    ': keep-alive',
    '',
  ].join('\n')

  const messages = parseSseMessages(stream)
  const events = parseWarRoomEventStream(stream)

  assert.equal(messages.length, 1)
  assert.equal(messages[0].id, 'fixture-session:1')
  assert.equal(events[0].event_type, 'session_started')
})

test('client fetches snapshot-first dashboard endpoints', async () => {
  const calls = []
  const client = createWarRoomApiClient({
    baseUrl: 'http://war-room.local',
    fetchFn: async (url) => {
      calls.push(String(url))
      if (String(url).endsWith('/latest')) {
        return jsonResponse(fixtureSnapshot)
      }
      if (String(url).endsWith('/latest/summary')) {
        return jsonResponse(fixtureSnapshotSummary)
      }
      if (String(url).endsWith('/latest/export')) {
        return new Response(fixtureSnapshotExportText, { status: 200 })
      }
      throw new Error(`Unexpected URL: ${url}`)
    },
  })

  const snapshot = await client.fetchLatestSnapshot()
  const summary = await client.fetchLatestSnapshotSummary()
  const exportText = await client.fetchLatestSnapshotExport()

  assert.equal(snapshot.snapshot_id, fixtureSnapshot.snapshot_id)
  assert.equal(summary.countries[1].coverage_status, 'provisional')
  assert.equal(summary.relationships[0].category, 'economy_trade')
  assert.equal(exportText, fixtureSnapshotExportText)
  assert.deepEqual(calls, [
    'http://war-room.local/api/snapshots/latest',
    'http://war-room.local/api/snapshots/latest/summary',
    'http://war-room.local/api/snapshots/latest/export',
  ])
})
