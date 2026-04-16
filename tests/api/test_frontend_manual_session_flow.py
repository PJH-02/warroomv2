from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import create_app


def test_frontend_demo_snapshot_runs_end_to_end(tmp_path: Path) -> None:
    client = TestClient(
        create_app(
            database_path=tmp_path / 'metadata.sqlite3',
            artifact_root=tmp_path / 'artifacts',
        )
    )

    create_response = client.post(
        '/api/sessions',
        json={
            'room_id': 'macro-room',
            'session_id': 'frontend-demo',
            'metadata': {'operator': 'frontend'},
        },
    )
    assert create_response.status_code == 201

    session_id = create_response.json()['session_id']
    prepare_response = client.post(
        f'/api/sessions/{session_id}/prepare',
        json={'data_mode': 'demo', 'debate_mode': 'deterministic'},
    )
    assert prepare_response.status_code == 200

    run_response = client.post(
        f'/api/sessions/{session_id}/run',
        json={'attack_budget': 4},
    )
    assert run_response.status_code == 200
    assert run_response.json()['session']['status'] == 'completed'

    artifacts_response = client.get(f'/api/sessions/{session_id}/artifacts')
    assert artifacts_response.status_code == 200
    bundle = artifacts_response.json()
    assert bundle['house_view']['session_id'] == session_id
    assert len(bundle['debate_trace']['messages']) > 0
    assert len(bundle['evidence']) == 6
    assert bundle['house_report']['consequence_ids']
    assert bundle['geo_relationships']['nodes']
    assert bundle['coverage']['packet_status']['US_PACKET'] is True
    assert bundle['country_briefs']
