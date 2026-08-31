import assert from 'node:assert/strict'
import test from 'node:test'

import { fixtureArtifactsBundle } from '../.tmp/web-tests/fixtures/sessionFixtures.js'
import { buildFinalCallBriefViewModel } from '../.tmp/web-tests/viewModels/reportViewModel.js'

const enrichedFinalCallBrief = {
  ...fixtureArtifactsBundle.house_report.final_call_brief,
  final_call: 'Final call is grounded in actual debate outputs.',
  macro_summary: 'Macro summary from PM synthesis, not a static placeholder.',
  geopolitical_summary: 'Geopolitical summary includes USD and Korea spillover paths.',
  debate_summary: 'Debate summary references challenger attacks and arbiter verdicts.',
  analyst_runs: [
    {
      role: 'us_equity_manager',
      phase: 'opening_claims',
      mode: 'llm',
      status: 'completed',
      summary: 'Treasury repricing supports quality growth leadership',
      evidence_refs: ['us-rates', 'us-dollar'],
      message_id: 'turn-1',
      provider: 'primary',
      model: 'glm-4.5-flash',
      degraded_reason: null,
    },
    {
      role: 'portfolio_manager',
      phase: 'pm_synthesis',
      mode: 'llm',
      status: 'completed',
      summary: 'PM synthesis reconciles rates, exports, and USD spillover.',
      evidence_refs: ['us-rates', 'kr-fx', 'spillover-usd'],
      message_id: 'turn-2',
      provider: 'primary',
      model: 'glm-4.7-flash',
      degraded_reason: null,
    },
  ],
  provenance: {
    generation_mode: 'llm_debate',
    generated_by_stage: 'pm_synthesis',
    source_message_ids: ['turn-1', 'turn-2'],
    source_claim_ids: ['claim-1'],
    llm_active_stages: ['opening_claims', 'pm_synthesis'],
    llm_degraded_stages: [],
    llm_provider_by_stage: { pm_synthesis: 'primary' },
    llm_model_by_stage: { pm_synthesis: 'glm-4.7-flash' },
  },
}

test('final call brief view model preserves debate summaries, analyst runs, and provenance', () => {
  const bundle = {
    ...fixtureArtifactsBundle,
    house_report: {
      ...fixtureArtifactsBundle.house_report,
      final_call_brief: enrichedFinalCallBrief,
    },
  }

  const viewModel = buildFinalCallBriefViewModel(bundle.house_report, bundle)

  assert.equal(viewModel.macroSummary.body, enrichedFinalCallBrief.macro_summary)
  assert.equal(viewModel.geopoliticalSummary.body, enrichedFinalCallBrief.geopolitical_summary)
  assert.equal(viewModel.debateSummary.body, enrichedFinalCallBrief.debate_summary)
  assert.equal(viewModel.analystRuns.length, enrichedFinalCallBrief.analyst_runs.length)
  assert.equal(viewModel.analystRuns[0].mode.raw, 'llm')
  assert.equal(viewModel.provenance.generationMode.raw, 'llm_debate')
  assert.deepEqual(viewModel.provenance.sourceIds, ['claim-1', 'turn-1', 'turn-2'])
})


test('final call brief view model uses persisted analyst-run final_call_brief without legacy fallback collapse', () => {
  const analystBundle = {
    ...fixtureArtifactsBundle,
    house_report: {
      ...fixtureArtifactsBundle.house_report,
      final_call_brief: {
        final_call: 'Executive summary',
        macro_summary: 'Macro section',
        geopolitical_summary: 'Geopolitical section',
        debate_summary: 'Critic section',
        generation_mode: 'llm_debate',
        us_implication: '미국 시사점: Macro section',
        kr_implication: '한국 시사점: Geopolitical section',
        top_risks: ['Policy'],
        evidence_cards: [],
        country_analysts: [],
        analyst_runs: [],
        provenance: {
          generation_mode: 'llm_debate',
          generated_by_stage: 'report_writer',
          source_message_ids: [],
          source_claim_ids: [],
          llm_active_stages: ['iterative_debate', 'report_writer'],
          llm_degraded_stages: [],
          llm_provider_by_stage: {},
          llm_model_by_stage: {},
        },
      },
    },
  }

  const viewModel = buildFinalCallBriefViewModel(analystBundle.house_report, analystBundle)

  assert.equal(viewModel.macroSummary.body, 'Macro section')
  assert.equal(viewModel.geopoliticalSummary.body, 'Geopolitical section')
  assert.equal(viewModel.debateSummary.body, 'Critic section')
  assert.deepEqual(viewModel.fallbackNotes, [
    'analyst_runs missing; showing debate_trace turns when available.',
    'evidence_cards missing; rebuilt cards from evidence_refs.',
    'country_analysts missing; rebuilt country analyst cards from country_briefs/evidence.',
  ])
})
