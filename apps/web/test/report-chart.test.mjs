import assert from 'node:assert/strict'
import test from 'node:test'
import { buildResearchChart, chartValue } from '../.tmp/web-tests/viewModels/researchViewModel.js'
import { parseResearchCharts } from '../.tmp/web-tests/api/researchValidation.js'

const chart = { chart_id: 'spread', chart_type: 'line', title: 'Yield spread', x_label: 'Date', y_label: '10Y − 2Y', unit: 'basis_point', zero_line: true, as_of: '2026-09-17T00:00:00Z', source_ids: ['FRED'], metric_ids: ['m1'], series: [{ name: 'Spread', metric_id: 'm1', points: [{ x: '2026-09-14', value: '-10.25', status: 'observed' }, { x: '2026-09-15', value: null, status: 'missing' }, { x: '2026-09-16', value: '20.5', status: 'observed' }] }], release_markers: [{ date: '2026-09-15', label: 'Release' }] }

test('chart preserves API numbers and gaps instead of connecting missing observations', () => {
  const [validated] = parseResearchCharts([chart])
  const model = buildResearchChart(validated, 640)
  assert.deepEqual(model.series[0].points.map((point) => point.value), [-10.25, 20.5])
  assert.equal(model.missingCount, 1)
  assert.equal(model.series[0].path.match(/M/g).length, 2)
  assert.ok(model.yDomain[0] < 0 && model.yDomain[1] > 0)
  assert.ok(model.zeroY > 0 && model.zeroY < model.plotHeight)
  assert.equal(model.releaseMarkers[0].label, 'Release')
  assert.equal(chart.unit, 'basis_point')
})

test('small and empty charts have finite scales and retain nulls', () => {
  const model = buildResearchChart({ ...chart, series: [{ name: 'Empty', metric_id: 'm1', points: [{ x: '2026-09-15', value: null, status: 'unavailable' }] }] }, 280)
  assert.equal(model.empty, true)
  assert.equal(model.width, 280)
  assert.ok(model.yTicks.every((tick) => Number.isFinite(tick.y)))
  assert.equal(chartValue({ x: 'x', value: null, status: 'missing' }), null)
  assert.equal(chartValue({ x: 'x', value: '0', status: 'observed_zero' }), 0)
})

test('bar and scatter scales retain negative values and numeric x coordinates', () => {
  const points = [{ x: 1, value: -3, status: 'observed' }, { x: 10, value: 7, status: 'observed' }]
  const model = buildResearchChart({ ...chart, chart_type: 'scatter', series: [{ name: 'Pair', metric_id: 'm1', points }] }, 600)
  assert.ok(model.series[0].points[0].x < model.series[0].points[1].x)
  const bars = buildResearchChart({ ...chart, chart_type: 'bar', zero_line: false, series: [{ name: 'Contribution', metric_id: 'm1', points: [{ x: 'Current month', value: 2, status: 'observed' }] }] }, 600)
  assert.ok(bars.yDomain[0] <= 0)
  assert.ok(Number.isFinite(bars.barWidth))
})

test('chart API rejects invalid numbers instead of silently drawing zeros', () => {
  for (const value of ['', 'NaN', 'Infinity', true]) {
    assert.throws(() => parseResearchCharts([{ ...chart, series: [{ name: 'Bad', metric_id: 'm1', points: [{ x: '2026-09-17', value, status: 'observed' }] }] }]))
  }
})
