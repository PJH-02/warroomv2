from __future__ import annotations

from pathlib import Path

from tests.api.helpers import make_client, run_completed_session


def test_artifact_routes_fetch_drilldown_bundle_and_named_artifacts(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    run_completed_session(client)

    bundle_response = client.get('/api/sessions/session-a/artifacts')

    assert bundle_response.status_code == 200
    bundle = bundle_response.json()
    assert {item['evidence_id'] for item in bundle['evidence']} >= {'us-rates', 'kr-fx'}
    assert bundle['house_view']['session_id'] == 'session-a'
    assert bundle['debate_trace']['messages'][-1]['phase'] == 'pm_synthesis'
    assert bundle['claim_survival']
    assert 'spillover' in bundle['house_view']['spillover_interpretation'].lower()
    assert bundle['house_report']['title'] == '하우스 최종 콜'
    final_call_brief = bundle['house_report']['final_call_brief']
    assert final_call_brief['macro_summary']
    assert final_call_brief['geopolitical_summary']
    assert final_call_brief['debate_summary']
    assert final_call_brief['analyst_runs']
    provenance = final_call_brief['provenance']
    assert provenance['generation_mode'] == 'deterministic_projection'
    assert provenance['source_message_ids']
    assert provenance['source_claim_ids']
    assert '매크로 요약' in final_call_brief['final_call']
    assert bundle['debate_consequence_trace']['items']
    assert bundle['geo_relationships']['nodes']
    assert bundle['coverage']['packet_status']['US_PACKET'] is True
    assert bundle['country_briefs'][0]['country_code'] == 'us'

    evidence_response = client.get('/api/evidence/us-rates')
    assert evidence_response.status_code == 200
    assert evidence_response.json()['evidence_id'] == 'us-rates'

    claims_response = client.get('/api/sessions/session-a/claims')
    assert claims_response.status_code == 200
    assert claims_response.json()[0]['support_evidence_ids']

    debate_trace_response = client.get('/api/sessions/session-a/debate-trace')
    assert debate_trace_response.status_code == 200
    assert debate_trace_response.json()['messages'][0]['turn_index'] == 0

    house_view_response = client.get('/api/sessions/session-a/house-view')
    assert house_view_response.status_code == 200
    assert house_view_response.json()['us_view']

    delta_response = client.get('/api/sessions/session-a/delta')
    assert delta_response.status_code == 200
    assert delta_response.json() == []


def test_artifact_routes_return_minimal_error_envelope_for_missing_artifact(tmp_path: Path) -> None:
    client = make_client(tmp_path)

    response = client.get('/api/sessions/missing/house-view')

    assert response.status_code == 404
    assert response.json()['detail'] == {
        'error_code': 'artifact_not_found',
        'message': "Artifact 'house_view' is not available for session missing",
        'session_id': 'missing',
        'retryable': False,
    }
