import assert from 'node:assert/strict'
import test from 'node:test'
import { createWarRoomApiClient } from '../.tmp/web-tests/api/client.js'
import { canExportResearchData, orderedResearchFeed, researchSourceUrl, researchStatusLabel, selectedResearchReport } from '../.tmp/web-tests/viewModels/researchViewModel.js'

const original = { report_id: 'report:1', issue_id: 'issue:1', version: 1, status: 'partial', title: 'Inflation change', summary: 'Verified finding', data_as_of: '2026-09-16T00:00:00Z', published_at: '2026-09-16T01:00:00Z', source_ids: ['BLS'], chart_ids: [], partial_reasons: ['insufficient history'], corrected_from: null }
const corrected = { ...original, report_id: 'report:2', version: 2, status: 'corrected', published_at: '2026-09-17T01:00:00Z', corrected_from: original.report_id }

test('feed keeps correction history and current selection through refresh', () => {
  assert.deepEqual(orderedResearchFeed([original, corrected]).map((item) => item.report_id), ['report:2', 'report:1'])
  assert.equal(selectedResearchReport([original, corrected], original.report_id), original.report_id)
  assert.equal(selectedResearchReport([original, corrected], null), corrected.report_id)
  assert.equal(selectedResearchReport([], original.report_id), null)
  assert.equal(researchStatusLabel('partial'), '부분 결과')
  assert.equal(researchStatusLabel('pending'), '분석 대기')
  assert.equal(researchStatusLabel('failed'), '실패')
})

test('source links allow only web URLs and export requires explicit permission for every source', () => {
  assert.equal(researchSourceUrl({ source_id: 'bad', url: 'javascript:alert(1)' }), null)
  assert.equal(researchSourceUrl({ source_id: 'BLS', url: 'https://www.bls.gov/' }), 'https://www.bls.gov/')
  assert.equal(canExportResearchData(['BLS'], [{ source_id: 'BLS' }]), false)
  assert.equal(canExportResearchData(['BLS', 'FRED'], [{ source_id: 'BLS', export_allowed: true }]), false)
  assert.equal(canExportResearchData(['BLS'], [{ source_id: 'BLS', export_allowed: true }]), true)
})

test('research client uses read-only routes and preserves report status and API values', async () => {
  const calls = []
  const client = createWarRoomApiClient({ baseUrl: 'http://test/', fetchFn: async (url, init = {}) => {
    calls.push([url, init.method ?? 'GET'])
    const body = url.endsWith('/api/reports') ? [original, corrected] : url.endsWith('/charts') || url.endsWith('/sources') ? [] : url.endsWith('/status') ? { queue_length: 2, sources: [] } : { ...corrected, sections: [{ title: 'Confirmed', body: 'Verified finding' }] }
    return new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json' } })
  } })
  assert.equal((await client.listResearchReports())[0].partial_reasons[0], 'insufficient history')
  assert.equal((await client.fetchResearchReport('report:2')).corrected_from, 'report:1')
  await client.fetchResearchCharts('report:2')
  await client.fetchResearchSources('report:2')
  assert.equal((await client.fetchResearchStatus()).queue_length, 2)
  assert.deepEqual(calls.map(([url]) => url), ['http://test/api/reports', 'http://test/api/reports/report%3A2', 'http://test/api/reports/report%3A2/charts', 'http://test/api/reports/report%3A2/sources', 'http://test/api/research/status'])
  assert.ok(calls.every(([, method]) => method === 'GET'))
})
