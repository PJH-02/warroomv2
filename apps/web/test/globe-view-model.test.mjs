import assert from 'node:assert/strict'
import test from 'node:test'

import { fixtureArtifactsBundle } from '../.tmp/web-tests/fixtures/sessionFixtures.js'
import { buildGlobeViewModel } from '../.tmp/web-tests/viewModels/globeViewModel.js'

test('buildGlobeViewModel derives trusted nodes from frozen evidence and house view copy', () => {
  const globe = buildGlobeViewModel(fixtureArtifactsBundle)

  assert.equal(globe.nodes.length, 3)

  const usNode = globe.nodes.find((node) => node.id === 'us')
  const krNode = globe.nodes.find((node) => node.id === 'kr')
  const globalNode = globe.nodes.find((node) => node.id === 'global')

  assert.ok(usNode)
  assert.ok(krNode)
  assert.ok(globalNode)
  assert.match(usNode.summary, /U\.S\. base case/i)
  assert.match(krNode.summary, /Korea base case/i)
  assert.match(globalNode.summary, /spillover risk/i)
  assert.equal(usNode.evidenceCount, 2)
  assert.equal(krNode.evidenceCount, 2)
  assert.equal(globalNode.evidenceCount, 2)
})

test('buildGlobeViewModel derives relationship arcs with linked debate turns', () => {
  const globe = buildGlobeViewModel(fixtureArtifactsBundle)
  const usKrArc = globe.arcs.find((arc) => arc.id === 'us-kr')

  assert.ok(usKrArc)
  assert.match(usKrArc.label, /U\.S\..*Korea/i)
  assert.equal(usKrArc.evidenceIds.includes('spillover-usd'), true)
  assert.equal(usKrArc.channels.includes('usd'), true)
  assert.equal(usKrArc.linkedMessages.some((message) => message.id === 'fixture-session:turn-0'), true)
  assert.equal(usKrArc.linkedMessages.some((message) => message.id === 'fixture-session:turn-1'), true)
})
