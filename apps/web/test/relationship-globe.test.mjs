import assert from 'node:assert/strict'
import test from 'node:test'

import {
  buildGlobeContextCountries,
  buildGlobeRelationshipArcs,
  buildSnapshotRelationshipPairs,
  relationshipColor,
} from '../.tmp/web-tests/viewModels/relationshipViewModel.js'
import { fixtureSnapshotSummary } from '../.tmp/web-tests/fixtures/sessionFixtures.js'

test('relationship globe view model keeps broad context separate from active WarRoom arcs', () => {
  const pairs = buildSnapshotRelationshipPairs(fixtureSnapshotSummary.relationships)
  const countries = buildGlobeContextCountries(pairs)
  const arcs = buildGlobeRelationshipArcs(pairs)

  assert.equal(countries.length > 5, true)
  assert.equal(countries.filter((country) => country.active).length <= countries.length, true)
  assert.equal(arcs.length > 0, true)
  assert.equal(arcs.some((arc) => arc.evidenceRefs.length > 0 && !arc.referenceOnly), true)
  assert.equal(arcs.some((arc) => arc.referenceOnly), true)
})

test('relationship category colors are deterministic', () => {
  assert.deepEqual(relationshipColor('economy_trade'), [67, 232, 151, 205])
  assert.deepEqual(relationshipColor('competition'), [192, 132, 252, 215])
  assert.deepEqual(relationshipColor('unknown'), relationshipColor('tension_conflict'))
})
